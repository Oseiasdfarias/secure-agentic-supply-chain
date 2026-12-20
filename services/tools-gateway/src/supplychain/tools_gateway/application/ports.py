"""Repository ports. Implementations: in-memory fakes (tests) and JSONL (local), DynamoDB (AWS, planned)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from supplychain.domain.approval import ApprovalRecord, Decision
from supplychain.domain.catalog import InventoryItem, Sku, Supplier
from supplychain.domain.identifiers import Cpf
from supplychain.domain.orders import Order
from supplychain.domain.people import Customer, Driver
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


class ApprovalLedger(Protocol):
    """Approvals kept as records, with the orders they caused (P15, ADR 0027).

    Implementations: in-memory (local), Valkey with one Lua script (stack), DynamoDB with one
    TransactWriteItems (AWS). In each the decision and the order are stored in one atomic step."""

    def request(self, record: ApprovalRecord) -> None: ...
    def get(self, approval_id: str) -> ApprovalRecord | None:
        """Record if known and (pending and unexpired) or decided within retention; else None."""
        ...

    def pending(self) -> Sequence[ApprovalRecord]:
        """Pending, unexpired records, oldest first."""
        ...

    def decide(
        self, approval_id: str, decision: Decision, by: str, at: datetime, order: ReorderRequest | None
    ) -> bool:
        """Atomic: True only if the record was pending, unexpired and intact; then the decision and (on
        approve) the order are stored together. False otherwise; nothing stored."""
        ...

    def orders(self) -> Sequence[ReorderRequest]: ...


class CustomerRepository(Protocol):
    def get(self, customer_id: str) -> Customer | None: ...
    def find_by_cpf(self, cpf: Cpf) -> Customer | None: ...


class DriverRepository(Protocol):
    def get(self, driver_id: str) -> Driver | None: ...
