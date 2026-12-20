"""In-memory adapters for write models (local stand-ins; Valkey on the stack, DynamoDB in the AWS phase)."""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Callable, Sequence
from datetime import datetime

from supplychain.domain.approval import RECORD_RETENTION, ApprovalRecord, Decision, Status
from supplychain.domain.procurement import ReorderRequest

STATUS = {Decision.APPROVE: Status.APPROVED, Decision.REJECT: Status.REJECTED}


class InMemoryApprovalLedger:
    """Approval records and their orders for the lifetime of the process. One lock covers both, so the
    decision and the order are one step (P15). Thread-safe (tools run in a thread pool)."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._records: dict[str, ApprovalRecord] = {}
        self._orders: list[ReorderRequest] = []
        self._lock = threading.Lock()

    def request(self, record: ApprovalRecord) -> None:
        with self._lock:
            self._records[record.action.id] = record

    def get(self, approval_id: str) -> ApprovalRecord | None:
        with self._lock:
            return self._visible(self._records.get(approval_id), self._clock())

    def pending(self) -> Sequence[ApprovalRecord]:
        now = self._clock()
        with self._lock:
            live = [
                r for r in self._records.values() if r.status is Status.PENDING and not r.action.expired(now)
            ]
        return sorted(live, key=lambda r: r.action.created_at)

    def decide(
        self, approval_id: str, decision: Decision, by: str, at: datetime, order: ReorderRequest | None
    ) -> bool:
        with self._lock:
            r = self._records.get(approval_id)
            if (
                r is None
                or r.status is not Status.PENDING
                or r.action.expired(self._clock())
                or not r.intact()
            ):
                return False
            decided = dataclasses.replace(
                r,
                status=STATUS[decision],
                decided_by=by,
                decided_at=at,
                executed_at=at if order is not None else None,
            )
            if order is not None:
                self._store_order(order)  # first: if it raises, the record stays pending
            self._records[approval_id] = decided
            return True

    def orders(self) -> Sequence[ReorderRequest]:
        with self._lock:
            return list(self._orders)

    def _store_order(self, order: ReorderRequest) -> None:
        self._orders.append(order)

    @staticmethod
    def _visible(r: ApprovalRecord | None, now: datetime) -> ApprovalRecord | None:
        if r is None:
            return None
        if r.status is Status.PENDING:
            return None if r.action.expired(now) else r
        if r.decided_at is None:
            return None
        return r if now < r.decided_at + RECORD_RETENTION else None
