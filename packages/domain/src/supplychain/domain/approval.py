"""Approval: a write the agent asked for waits here until a human decides (P04, ADR 0018)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

APPROVAL_TTL = timedelta(hours=24)


class Decision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


@dataclass(frozen=True, slots=True)
class PendingAction:
    """A write held for a human. ``payload`` is what the write needs; ``requested_by`` comes from a token."""

    id: str  # unguessable; also the write's idempotency key
    kind: str  # "reorder"
    payload: Mapping[str, str | int]
    requested_by: str
    created_at: datetime
    expires_at: datetime

    def expired(self, now: datetime) -> bool:
        return now >= self.expires_at
