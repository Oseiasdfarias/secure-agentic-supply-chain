"""One use case per tool. Each validates its input, asks a repository, and returns a view."""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import fmean

from supplychain.domain.approval import APPROVAL_TTL, ApprovalRecord, Decision, PendingAction, Status
from supplychain.domain.catalog import Sku
from supplychain.domain.errors import InvalidIdentifierError
from supplychain.domain.identifiers import Cpf
from supplychain.domain.orders import OrderStatus
from supplychain.domain.procurement import MAX_REORDER_QTY, MIN_REORDER_QTY, ReorderRequest
from supplychain.domain.quality import InspectionResult
from supplychain.security.idempotency import IdempotencyStore
from supplychain.tools_gateway.application.dto import (
    ApprovalStatusView,
    CustomerOrdersView,
    DecisionView,
    DeliveryDetailsView,
    InspectionView,
    ItemView,
    OrderView,
    PendingView,
    QualitySummary,
    SupplierView,
)
from supplychain.tools_gateway.application.errors import (
    AlreadyDecidedError,
    IntegrityError,
    InvalidInputError,
    NotFoundError,
)
from supplychain.tools_gateway.application.ports import (
    ApprovalLedger,
    CustomerRepository,
    DriverRepository,
    InspectionRepository,
    InventoryRepository,
    OrderRepository,
    SupplierRepository,
)

MIN_LIMIT, MAX_LIMIT = 1, 50
_SUPPLIER_ID = re.compile(r"S[0-9]{3}")
_ORDER_ID = re.compile(r"O[0-9]{4}")
audit = logging.getLogger("supplychain.audit")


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
    """Ask for a restock. Nothing is written: an approval record waits for a human (P04, P15; ADR 0018, 0027).

    ``requested_by`` comes from the caller's token, never from the model. ``request_key`` (P12, ADR 0019) is
    the caller's idempotency key for the whole question, a queue message id for example: with it, the same
    caller asking for the same write again gets the first pending action back instead of a second one."""

    def __init__(
        self,
        inventory: InventoryRepository,
        ledger: ApprovalLedger,
        clock: Callable[[], datetime],
        ttl: timedelta = APPROVAL_TTL,
        idempotency: IdempotencyStore | None = None,
    ) -> None:
        self._inventory = inventory
        self._ledger = ledger
        self._clock = clock
        self._ttl = ttl
        self._idempotency = idempotency

    def __call__(self, sku: str, qty: int, requested_by: str, request_key: str = "") -> PendingView:
        code = _sku(sku)
        if not MIN_REORDER_QTY <= qty <= MAX_REORDER_QTY:
            raise InvalidInputError(f"quantity must be between {MIN_REORDER_QTY} and {MAX_REORDER_QTY}")
        item = self._inventory.get(code)
        if item is None:
            raise NotFoundError("SKU")
        now = self._clock()
        action = PendingAction(
            secrets.token_urlsafe(16),
            "reorder",
            {"sku": code.value, "qty": qty},
            requested_by,
            now,
            now + self._ttl,
        )
        key = _idempotency_key(requested_by, request_key, code.value, qty) if request_key else ""
        if key and self._idempotency is not None:
            replay = self._replay(self._idempotency, key, action, now)
            if replay is not None:
                return replay
        evidence: dict[str, str | int] = {
            "stock": item.stock,
            "reorder_point": item.reorder_point,
            "supplier_id": item.supplier_id,
        }
        record = ApprovalRecord.requested(action, evidence)
        try:
            self._ledger.request(record)
        except Exception:
            if key and self._idempotency is not None:
                self._idempotency.forget(key)  # nothing was created: let a retry create it
            raise
        audit.info("approval %s requested by %s: reorder", action.id, requested_by)
        return PendingView.of(record)

    def _replay(
        self, idempotency: IdempotencyStore, key: str, action: PendingAction, now: datetime
    ) -> PendingView | None:
        """The first request's view if this key was claimed and that action still lives, else None (go on).

        The claim stores the action's id and expiry: the key outlives the action (7 days against 24 hours),
        so a late retry whose action has expired releases the key and creates a new one."""
        claim = f"{action.id}|{action.expires_at.isoformat()}"
        for _ in range(2):  # at most once more, after releasing an expired claim
            first = idempotency.claim(key, claim)  # claimed before the write: one winner
            if first is None:
                return None
            first_id, _, expires = first.partition("|")
            found = self._ledger.get(first_id)
            if found is not None:
                audit.info("approval %s: repeated request by %s, nothing new", first_id, action.requested_by)
                return PendingView.of(found, replayed=True)
            if not expires or now < datetime.fromisoformat(expires):
                # the winner has not stored it yet (a concurrent redelivery): same id, same request
                sku, qty = str(action.payload["sku"]), int(action.payload["qty"])
                by = action.requested_by
                return PendingView(first_id, "pending_approval", sku, qty, by, "", expires, True)
            idempotency.forget(key)  # the first action expired: this request starts over
        return None


def _idempotency_key(requested_by: str, request_key: str, sku: str, qty: int) -> str:
    """Caller, question and the write's own arguments: two different writes in one question stay two."""
    raw = "\x1f".join((requested_by, request_key, "reorder", sku, str(qty)))
    return "reorder:" + hashlib.sha256(raw.encode()).hexdigest()


class ListPending:
    def __init__(self, ledger: ApprovalLedger) -> None:
        self._ledger = ledger

    def __call__(self) -> list[PendingView]:
        return [PendingView.of(r) for r in self._ledger.pending()]


PAST = {Decision.APPROVE: "approved", Decision.REJECT: "rejected"}


class DecideAction:
    """A human's decision on an approval record. Not a tool: reachable only through the approval routes.

    The decision and the order it causes are one atomic step in the ledger (P15, ADR 0027): a crash or a
    failed write leaves the record pending and no order, never one without the other. The approval id is the
    order's idempotency key, so a double click or a retry never orders twice."""

    def __init__(self, ledger: ApprovalLedger, clock: Callable[[], datetime]) -> None:
        self._ledger = ledger
        self._clock = clock

    def __call__(self, action_id: str, decision: Decision, decided_by: str) -> DecisionView:
        action = self._check(self._ledger.get(action_id)).action
        sku, qty = str(action.payload["sku"]), int(action.payload["qty"])
        now = self._clock()
        order = (
            ReorderRequest(Sku(sku), qty, action.requested_by, now, action.id, decided_by)
            if decision is Decision.APPROVE
            else None
        )
        if not self._ledger.decide(action_id, decision, decided_by, now, order):
            self._check(self._ledger.get(action_id))
            raise AlreadyDecidedError  # it was pending a moment ago: someone else decided first
        audit.info("approval %s %s by %s", action.id, PAST[decision], decided_by)
        return DecisionView(action.id, decision.value, decided_by, sku, qty)

    @staticmethod
    def _check(record: ApprovalRecord | None) -> ApprovalRecord:
        if record is None:
            raise NotFoundError("approval")
        if record.status is not Status.PENDING:
            raise AlreadyDecidedError
        if not record.intact():
            audit.warning("approval %s refused: stored arguments changed", record.action.id)
            raise IntegrityError
        return record


class GetApprovalStatus:
    """A tool: the status of an approval the caller asked for (P15, ADR 0027). Read-only.

    Another caller's approval answers exactly like an unknown id: the tool does not tell one agent what
    another one asked for, nor that the id exists."""

    def __init__(self, ledger: ApprovalLedger) -> None:
        self._ledger = ledger

    def __call__(self, approval_id: str, requested_by: str) -> ApprovalStatusView:
        record = self._ledger.get(approval_id) if _APPROVAL_ID.fullmatch(approval_id) else None
        if record is None or record.action.requested_by != requested_by:
            raise NotFoundError("approval")
        return ApprovalStatusView.of(record)


_APPROVAL_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")  # what secrets.token_urlsafe gives; never a key path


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
    get_approval_status: GetApprovalStatus
    get_delivery_details: GetDeliveryDetails
    find_orders_by_customer_cpf: FindOrdersByCustomerCpf
