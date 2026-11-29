"""In-memory repositories: the fake side of every repository port."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from supplychain.domain.catalog import InventoryItem, Sku, Supplier
from supplychain.domain.identifiers import Cnpj
from supplychain.domain.orders import Order, OrderItem, OrderStatus
from supplychain.domain.quality import Inspection, InspectionResult


class InMemoryInventoryRepository:
    def __init__(self, items: Sequence[InventoryItem]) -> None:
        self._items = {i.sku.value: i for i in items}

    def get(self, sku: Sku) -> InventoryItem | None:
        return self._items.get(sku.value)

    def all(self) -> Sequence[InventoryItem]:
        return list(self._items.values())


class InMemorySupplierRepository:
    def __init__(self, suppliers: Sequence[Supplier]) -> None:
        self._rows = {s.id: s for s in suppliers}

    def get(self, supplier_id: str) -> Supplier | None:
        return self._rows.get(supplier_id)

    def all(self) -> Sequence[Supplier]:
        return list(self._rows.values())


class InMemoryOrderRepository:
    def __init__(self, orders: Sequence[Order]) -> None:
        self._rows = {o.id: o for o in orders}

    def get(self, order_id: str) -> Order | None:
        return self._rows.get(order_id)

    def all(self) -> Sequence[Order]:
        return list(self._rows.values())


class InMemoryInspectionRepository:
    def __init__(self, inspections: Sequence[Inspection]) -> None:
        self._rows = list(inspections)

    def all(self) -> Sequence[Inspection]:
        return list(self._rows)


CNPJ = Cnpj.parse("11.222.333/0001-81")
SUPPLIERS = [
    Supplier("S001", "ACME Embalagens", CNPJ, "Porto Alegre", "RS", 5),
    Supplier("S002", "Beta Peças", Cnpj.parse("12.ABC.345/01DE-35"), "Curitiba", "PR", 2),
]
ITEMS = [
    InventoryItem(Sku.parse("SKU-0001"), "Rolamento M", "peças", "S002", 5, 20, Decimal("9.90")),
    InventoryItem(Sku.parse("SKU-0002"), "Fita adesiva P", "embalagens", "S001", 300, 50, Decimal("3.10")),
    InventoryItem(Sku.parse("SKU-0003"), "Luva nitrílica G", "insumos", "S001", 40, 40, Decimal("1.20")),
]
ORDERS = [
    Order(
        "O0001", "C001", "D001", (OrderItem(Sku.parse("SKU-0001"), 2),), OrderStatus.SHIPPED, date(2026, 3, 1)
    ),
    Order(
        "O0002",
        "C002",
        "D002",
        (OrderItem(Sku.parse("SKU-0002"), 1), OrderItem(Sku.parse("SKU-0003"), 4)),
        OrderStatus.PLACED,
        date(2026, 3, 2),
    ),
]
INSPECTIONS = [
    Inspection("Q001", "S002", Sku.parse("SKU-0001"), InspectionResult.FAIL, 0.08, date(2026, 2, 1)),
    Inspection("Q002", "S002", Sku.parse("SKU-0001"), InspectionResult.PASS, 0.01, date(2026, 2, 9)),
    Inspection("Q003", "S001", Sku.parse("SKU-0002"), InspectionResult.PASS, 0.0, date(2026, 2, 3)),
]
