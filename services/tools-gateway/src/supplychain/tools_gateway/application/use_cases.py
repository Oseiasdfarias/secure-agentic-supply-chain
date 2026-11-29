"""One use case per tool. Each validates its input, asks a repository, and returns a view."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from statistics import fmean

from supplychain.domain.catalog import Sku
from supplychain.domain.errors import InvalidEntityError, InvalidIdentifierError
from supplychain.domain.identifiers import Cpf
from supplychain.domain.orders import OrderStatus
from supplychain.domain.procurement import MAX_REORDER_QTY, MIN_REORDER_QTY, ReorderRequest
from supplychain.domain.quality import InspectionResult
from supplychain.tools_gateway.application.dto import (
    CustomerOrdersView,
    DeliveryDetailsView,
    InspectionView,
    ItemView,
    OrderView,
    QualitySummary,
    ReorderView,
    SupplierView,
)
from supplychain.tools_gateway.application.errors import InvalidInputError, NotFoundError
from supplychain.tools_gateway.application.ports import (
    CustomerRepository,
    DriverRepository,
    InspectionRepository,
    InventoryRepository,
    OrderRepository,
    ReorderLog,
    SupplierRepository,
)

MIN_LIMIT, MAX_LIMIT = 1, 50
_SUPPLIER_ID = re.compile(r"S[0-9]{3}")
_ORDER_ID = re.compile(r"O[0-9]{4}")


def _clamp(limit: int) -> int:
    return max(MIN_LIMIT, min(MAX_LIMIT, limit))


def _sku(value: str) -> Sku:
    try:
        return Sku.parse(value)
    except InvalidIdentifierError as e:
        raise InvalidInputError("invalid SKU") from e


def _checked(value: str, pattern: re.Pattern[str], kind: str) -> str:
    candidate = value.strip().upper()
    if not pattern.fullmatch(candidate):
        raise InvalidInputError(f"invalid {kind} id")
    return candidate


class GetItem:
    def __init__(self, inventory: InventoryRepository) -> None:
        self._inventory = inventory

    def __call__(self, sku: str) -> ItemView:
        item = self._inventory.get(_sku(sku))
        if item is None:
            raise NotFoundError("SKU")
        return ItemView.of(item)


class ListLowStock:
    """Items at or below their reorder point, most urgent first."""

    def __init__(self, inventory: InventoryRepository) -> None:
        self._inventory = inventory

    def __call__(self, limit: int = 10) -> list[ItemView]:
        low = [i for i in self._inventory.all() if i.needs_reorder]
        low.sort(key=lambda i: (i.stock - i.reorder_point, i.sku.value))
        return [ItemView.of(i) for i in low[: _clamp(limit)]]


class GetSupplier:
    def __init__(self, suppliers: SupplierRepository) -> None:
        self._suppliers = suppliers

    def __call__(self, supplier_id: str) -> SupplierView:
        supplier = self._suppliers.get(_checked(supplier_id, _SUPPLIER_ID, "supplier"))
        if supplier is None:
            raise NotFoundError("supplier")
        return SupplierView.of(supplier)


class ListSuppliers:
    def __init__(self, suppliers: SupplierRepository) -> None:
        self._suppliers = suppliers

    def __call__(self, min_rating: int = 1) -> list[SupplierView]:
        rows = sorted(
            (s for s in self._suppliers.all() if s.rating >= min_rating), key=lambda s: (-s.rating, s.id)
        )
        return [SupplierView.of(s) for s in rows]


class GetOrderStatus:
    def __init__(self, orders: OrderRepository) -> None:
        self._orders = orders

    def __call__(self, order_id: str) -> OrderView:
        order = self._orders.get(_checked(order_id, _ORDER_ID, "order"))
        if order is None:
            raise NotFoundError("order")
        return OrderView.of(order)


class ListOrdersByStatus:
    def __init__(self, orders: OrderRepository) -> None:
        self._orders = orders

    def __call__(self, status: str, limit: int = 20) -> list[OrderView]:
        try:
            wanted = OrderStatus(status.strip().lower())
        except ValueError as e:
            options = ", ".join(s.value for s in OrderStatus)
            raise InvalidInputError(f"unknown status; use one of: {options}") from e
        rows = sorted((o for o in self._orders.all() if o.status is wanted), key=lambda o: o.id)
        return [OrderView.of(o) for o in rows[: _clamp(limit)]]


class GetInspections:
    def __init__(self, inspections: InspectionRepository) -> None:
        self._inspections = inspections

    def __call__(
        self, supplier_id: str | None = None, sku: str | None = None, limit: int = 20
    ) -> list[InspectionView]:
        supplier = _checked(supplier_id, _SUPPLIER_ID, "supplier") if supplier_id else None
        code = _sku(sku).value if sku else None
        rows = [
            i
            for i in self._inspections.all()
            if (supplier is None or i.supplier_id == supplier) and (code is None or i.sku.value == code)
        ]
        rows.sort(key=lambda i: i.id)
        return [InspectionView.of(i) for i in rows[: _clamp(limit)]]


class SupplierQualitySummary:
    def __init__(self, suppliers: SupplierRepository, inspections: InspectionRepository) -> None:
        self._suppliers = suppliers
        self._inspections = inspections

    def __call__(self, supplier_id: str) -> QualitySummary:
        sid = _checked(supplier_id, _SUPPLIER_ID, "supplier")
        if self._suppliers.get(sid) is None:
            raise NotFoundError("supplier")
        rows = [i for i in self._inspections.all() if i.supplier_id == sid]
        if not rows:
            return QualitySummary(sid, 0, 0.0, 0.0, ())
        passed = sum(i.result is InspectionResult.PASS for i in rows)
        failed = sorted({i.sku.value for i in rows if i.result is InspectionResult.FAIL})
        return QualitySummary(
            sid,
            len(rows),
            round(passed / len(rows), 4),
            round(fmean(i.defect_rate for i in rows), 4),
            tuple(failed),
        )


class RequestReorder:
    """Record a restock request. ``requested_by`` comes from the caller's token, never from the model."""

    def __init__(
        self, inventory: InventoryRepository, log: ReorderLog, clock: Callable[[], datetime]
    ) -> None:
        self._inventory = inventory
        self._log = log
        self._clock = clock

    def __call__(self, sku: str, qty: int, requested_by: str) -> ReorderView:
        code = _sku(sku)
        if not MIN_REORDER_QTY <= qty <= MAX_REORDER_QTY:
            raise InvalidInputError(f"quantity must be between {MIN_REORDER_QTY} and {MAX_REORDER_QTY}")
        if self._inventory.get(code) is None:
            raise NotFoundError("SKU")
        try:
            request = ReorderRequest(code, qty, requested_by, self._clock())
        except InvalidEntityError as e:
            raise InvalidInputError(str(e)) from e
        self._log.add(request)
        return ReorderView.of(request)


class GetDeliveryDetails:
    """Who receives and who delivers an order. Personal data: the PII boundary pseudonymizes it."""

    def __init__(
        self, orders: OrderRepository, customers: CustomerRepository, drivers: DriverRepository
    ) -> None:
        self._orders = orders
        self._customers = customers
        self._drivers = drivers

    def __call__(self, order_id: str) -> DeliveryDetailsView:
        order = self._orders.get(_checked(order_id, _ORDER_ID, "order"))
        if order is None:
            raise NotFoundError("order")
        customer = self._customers.get(order.customer_id)
        driver = self._drivers.get(order.driver_id)
        if customer is None or driver is None:
            raise NotFoundError("delivery party")
        return DeliveryDetailsView(
            order.id,
            order.status.value,
            customer.name,
            customer.phone,
            customer.address,
            driver.name,
            driver.plate.value,
            driver.carrier,
        )


class FindOrdersByCustomerCpf:
    """Orders of the customer with this CPF (the model passes a pseudonym; the boundary resolves it)."""

    def __init__(self, customers: CustomerRepository, orders: OrderRepository) -> None:
        self._customers = customers
        self._orders = orders

    def __call__(self, cpf: str) -> CustomerOrdersView:
        try:
            customer = self._customers.find_by_cpf(Cpf.parse(cpf))
        except InvalidIdentifierError as e:
            raise InvalidInputError("invalid CPF") from e
        if customer is None:
            raise NotFoundError("customer")
        orders = sorted((o for o in self._orders.all() if o.customer_id == customer.id), key=lambda o: o.id)
        rows = tuple((o.id, o.status.value, o.created_at.isoformat()) for o in orders)
        return CustomerOrdersView(customer.name, rows)


@dataclass(frozen=True, slots=True)
class UseCases:
    """Every tool's use case, wired by the composition root."""

    get_item: GetItem
    list_low_stock: ListLowStock
    get_supplier: GetSupplier
    list_suppliers: ListSuppliers
    get_order_status: GetOrderStatus
    list_orders_by_status: ListOrdersByStatus
    get_inspections: GetInspections
    supplier_quality_summary: SupplierQualitySummary
    request_reorder: RequestReorder
    get_delivery_details: GetDeliveryDetails
    find_orders_by_customer_cpf: FindOrdersByCustomerCpf
