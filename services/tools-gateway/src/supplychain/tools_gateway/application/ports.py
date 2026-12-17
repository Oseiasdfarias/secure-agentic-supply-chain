"""Repository ports. Implementations: in-memory fakes (tests) and JSONL (local), DynamoDB (AWS, planned)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from supplychain.domain.approval import Decision, PendingAction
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


class ReorderLog(Protocol):
    """Where reorder requests are recorded. Implementations: in-memory (local), DynamoDB (AWS, planned)."""

    def add(self, request: ReorderRequest) -> None: ...
    def all(self) -> Sequence[ReorderRequest]: ...


class PendingActions(Protocol):
    """Writes waiting for a human. Implementations: in-memory (local), Valkey with a TTL (stack)."""

    def add(self, action: PendingAction) -> None: ...
    def get(self, action_id: str) -> PendingAction | None:
        """None when unknown or expired (a decided action is still found: deciding it again is a conflict)."""
        ...

    def pending(self) -> Sequence[PendingAction]:
        """Undecided, unexpired actions, oldest first."""
        ...

    def decide(self, action_id: str, decision: Decision, by: str) -> bool:
        """Record the decision once: True for the first caller, False if it was already decided."""
        ...

    def undecide(self, action_id: str) -> None:
        """Withdraw a decision whose write failed: the action waits for a human again."""
        ...


class CustomerRepository(Protocol):
    def get(self, customer_id: str) -> Customer | None: ...
    def find_by_cpf(self, cpf: Cpf) -> Customer | None: ...


class DriverRepository(Protocol):
    def get(self, driver_id: str) -> Driver | None: ...
