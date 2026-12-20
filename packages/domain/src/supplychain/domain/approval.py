"""Approval: a write the agent asked for waits here until a human decides (P04, ADR 0018)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

APPROVAL_TTL = timedelta(hours=24)
RECORD_RETENTION = timedelta(days=365)  # a decided record outlives its action: later runs read it (P15)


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


Evidence = Mapping[str, str | int]


def args_hash(kind: str, payload: Mapping[str, str | int]) -> str:
    """What the human approved, as a digest: same kind and arguments, same hash, in any key order."""
    canonical = json.dumps({"kind": kind, "payload": dict(payload)}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


class Status(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class ApprovalRecord:
    """A pending action and what became of it (P15, ADR 0027).

    ``args_hash`` binds the decision to the exact arguments; ``evidence`` is what the gateway read from its
    own data when the write was asked for (never text from the model), shown to the person who decides."""

    action: PendingAction
    args_hash: str
    evidence: Evidence
    status: Status
    decided_by: str = ""
    decided_at: datetime | None = None
    executed_at: datetime | None = None

    @classmethod
    def requested(cls, action: PendingAction, evidence: Evidence) -> ApprovalRecord:
        return cls(action, args_hash(action.kind, action.payload), dict(evidence), Status.PENDING)

    def intact(self) -> bool:
        """False when the stored arguments no longer match the ones the record was created for."""
        return args_hash(self.action.kind, self.action.payload) == self.args_hash
