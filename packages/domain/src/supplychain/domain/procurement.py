"""Procurement: requests to restock a product."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from supplychain.domain.catalog import Sku
from supplychain.domain.errors import InvalidEntityError

MIN_REORDER_QTY, MAX_REORDER_QTY = 1, 10_000


@dataclass(frozen=True, slots=True)
class ReorderRequest:
    """A request to restock ``qty`` units of ``sku``, made by an authenticated client."""

    sku: Sku
    qty: int
    requested_by: str
    created_at: datetime
    approval_id: str = ""  # the pending action a human approved (P04): the write's idempotency key
    approved_by: str = ""

    def __post_init__(self) -> None:
        if not MIN_REORDER_QTY <= self.qty <= MAX_REORDER_QTY:
            raise InvalidEntityError(
                "reorder request", f"quantity must be {MIN_REORDER_QTY}..{MAX_REORDER_QTY}"
            )
