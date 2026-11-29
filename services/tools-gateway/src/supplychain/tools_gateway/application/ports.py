"""Repository ports. Implementations: in-memory fakes (tests) and JSONL (local), DynamoDB (AWS, planned)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from supplychain.domain.catalog import InventoryItem, Sku, Supplier
from supplychain.domain.orders import Order
from supplychain.domain.procurement import ReorderRequest
from supplychain.domain.quality import Inspection


class InventoryRepository(Protocol):
    def get(self, sku: Sku) -> InventoryItem | None: ...
    def all(self) -> Sequence[InventoryItem]: ...


class SupplierRepository(Protocol):
    def get(self, supplier_id: str) -> Supplier | None: ...
    def all(self) -> Sequence[Supplier]: ...


class OrderRepository(Protocol):
    def get(self, order_id: str) -> Order | None: ...
    def all(self) -> Sequence[Order]: ...


class InspectionRepository(Protocol):
    def all(self) -> Sequence[Inspection]: ...


class ReorderLog(Protocol):
    """Where reorder requests are recorded. Implementations: in-memory (local), DynamoDB (AWS, planned)."""

    def add(self, request: ReorderRequest) -> None: ...
    def all(self) -> Sequence[ReorderRequest]: ...
