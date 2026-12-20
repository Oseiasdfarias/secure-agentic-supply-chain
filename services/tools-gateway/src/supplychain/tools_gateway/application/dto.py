"""What tools return. Business views carry no personal data; person views do, and rely on the PII boundary.

Until the PII layer exists (M3), anything a tool returns may reach an external LLM, so views carry
ids instead of people (customer_id, driver_id) and companies instead of contact persons.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import ClassVar

from supplychain.domain.approval import ApprovalRecord, Status
from supplychain.domain.catalog import InventoryItem, Supplier
from supplychain.domain.orders import Order
from supplychain.domain.quality import Inspection
from supplychain.security.pii.model import PiiType


@dataclass(frozen=True, slots=True)
class _View:
    # Fields that hold personal data by construction, and their type: tokenized structurally (no NER).
    PERSONAL_FIELDS: ClassVar[dict[str, PiiType]] = {}

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ItemView(_View):
    sku: str
    name: str
    category: str
    supplier_id: str
    stock: int
    reorder_point: int
    needs_reorder: bool

    @classmethod
    def of(cls, item: InventoryItem) -> ItemView:
        return cls(
            item.sku.value,
            item.name,
            item.category,
            item.supplier_id,
            item.stock,
            item.reorder_point,
            item.needs_reorder,
        )


@dataclass(frozen=True, slots=True)
class SupplierView(_View):
    id: str
    name: str
    city: str
    uf: str
    rating: int

    @classmethod
    def of(cls, s: Supplier) -> SupplierView:
        return cls(s.id, s.name, s.city, s.uf, s.rating)


@dataclass(frozen=True, slots=True)
class OrderView(_View):
    id: str
    status: str
    created_at: str
    customer_id: str
    driver_id: str
    items: tuple[tuple[str, int], ...]
    total_units: int

    @classmethod
    def of(cls, o: Order) -> OrderView:
        items = tuple((i.sku.value, i.qty) for i in o.items)
        return cls(
            o.id, o.status.value, o.created_at.isoformat(), o.customer_id, o.driver_id, items, o.total_units
        )


@dataclass(frozen=True, slots=True)
class InspectionView(_View):
    id: str
    supplier_id: str
    sku: str
    result: str
    defect_rate: float
    date: str

    @classmethod
    def of(cls, i: Inspection) -> InspectionView:
        return cls(i.id, i.supplier_id, i.sku.value, i.result.value, i.defect_rate, i.date.isoformat())


@dataclass(frozen=True, slots=True)
class QualitySummary(_View):
    supplier_id: str
    inspections: int
    pass_rate: float
    avg_defect_rate: float
    failed_skus: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PendingView(_View):
    """A write held for a human: what the agent gets back instead of a done deed.

    ``evidence`` is what the gateway read from its own repositories when the request came in (stock,
    reorder point, supplier), never what the model wrote: the supervisor decides on facts (P15)."""

    approval_id: str
    status: str
    sku: str
    qty: int
    requested_by: str  # an OAuth client id, not a person
    created_at: str
    expires_at: str
    replayed: bool = (
        False  # the same request key came back (a retry or a redelivery): nothing new was created
    )
    evidence: dict[str, str | int] = field(default_factory=dict)

    @classmethod
    def of(cls, r: ApprovalRecord, replayed: bool = False) -> PendingView:
        a = r.action
        return cls(
            a.id,
            "pending_approval" if r.status is Status.PENDING else r.status.value,
            str(a.payload["sku"]),
            int(a.payload["qty"]),
            a.requested_by,
            a.created_at.isoformat(),
            a.expires_at.isoformat(),
            replayed,
            dict(r.evidence),
        )


@dataclass(frozen=True, slots=True)
class ApprovalStatusView(_View):
    """What became of an approval, for a later run that does not remember (P15). Read-only: knowing the
    status gives no way to change it. ``decided_by`` is a person: tokenized like any personal field."""

    PERSONAL_FIELDS: ClassVar[dict[str, PiiType]] = {"decided_by": PiiType.PERSON}

    approval_id: str
    status: str  # pending | approved | rejected
    kind: str
    sku: str
    qty: int
    args_hash: str  # what was approved, exactly: the hash of the arguments taken at request time
    decided_at: str
    decided_by: str
    executed: bool  # the order exists (stored in the same step as the approval)

    @classmethod
    def of(cls, r: ApprovalRecord) -> ApprovalStatusView:
        a = r.action
        return cls(
            a.id,
            r.status.value,
            a.kind,
            str(a.payload["sku"]),
            int(a.payload["qty"]),
            r.args_hash,
            r.decided_at.isoformat() if r.decided_at else "",
            r.decided_by,
            r.executed_at is not None,
        )


@dataclass(frozen=True, slots=True)
class DecisionView(_View):
    approval_id: str
    decision: str
    decided_by: str
    sku: str
    qty: int


@dataclass(frozen=True, slots=True)
class DeliveryDetailsView(_View):
    """Contains personal data: its personal fields are tokenized before the result is serialised."""

    PERSONAL_FIELDS: ClassVar[dict[str, PiiType]] = {
        "customer_name": PiiType.PERSON,
        "customer_phone": PiiType.PHONE,
        "delivery_address": PiiType.ADDRESS,
        "driver_name": PiiType.PERSON,
        "driver_plate": PiiType.PLATE,
    }

    order_id: str
    status: str
    customer_name: str
    customer_phone: str
    delivery_address: str
    driver_name: str
    driver_plate: str
    carrier: str


@dataclass(frozen=True, slots=True)
class CustomerOrdersView(_View):
    """Contains personal data: its personal fields are tokenized before the result is serialised."""

    PERSONAL_FIELDS: ClassVar[dict[str, PiiType]] = {"customer_name": PiiType.PERSON}

    customer_name: str
    orders: tuple[tuple[str, str, str], ...]  # (order id, status, created_at)
