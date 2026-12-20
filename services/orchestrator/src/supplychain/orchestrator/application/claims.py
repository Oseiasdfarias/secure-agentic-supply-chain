"""Task claims: who runs a session's job right now (P16, ADR 0028).

A claim is a lease (it lapses unless renewed) plus a fencing token: the token rises by one with every new
owner and never goes back, so a worker that stalled past its lease and wakes up holds an old token, and any
write fenced by the token (``done``, a result) is refused. Implementations: in-memory (tests and one process),
Valkey with one Lua script per operation (stack), DynamoDB with conditional writes (AWS)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

SESSION_LEASE = timedelta(seconds=120)  # renewed while the job runs; a dead worker frees it within 2 min


@dataclass(frozen=True, slots=True)
class Claim:
    resource: str
    owner: str
    token: int
    expires_at: datetime


class TaskClaims(Protocol):
    def claim(self, resource: str, owner: str, lease: timedelta) -> Claim | None:
        """The resource for ``owner`` if free, lapsed or already theirs; None while someone else holds it."""
        ...

    def renew(self, claim: Claim, lease: timedelta) -> Claim | None:
        """The same token with a later expiry; None if the claim was lost (lapsed or taken)."""
        ...

    def release(self, claim: Claim) -> None:
        """Let go, only if still the holder; the token stays, so the next owner gets a higher one."""
        ...

    def holds(self, claim: Claim) -> bool: ...

    def done(self, claim: Claim, evidence: Mapping[str, str]) -> bool:
        """Fenced: store done_at, owner, token and ``evidence`` only if ``claim`` is still current."""
        ...

    def last_done(self, resource: str) -> Mapping[str, str] | None: ...
