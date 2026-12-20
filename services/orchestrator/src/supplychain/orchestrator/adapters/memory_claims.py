"""TaskClaims in memory: one lock over every claim (P16). For tests and a single process."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from supplychain.orchestrator.application.claims import Claim


@dataclass
class _Row:
    owner: str = ""
    token: int = 0
    expires_at: datetime | None = None
    done: dict[str, str] = field(default_factory=dict)


class InMemoryTaskClaims:
    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._rows: dict[str, _Row] = {}
        self._lock = threading.Lock()

    def claim(self, resource: str, owner: str, lease: timedelta) -> Claim | None:
        now = self._clock()
        with self._lock:
            row = self._rows.setdefault(resource, _Row())
            if row.owner and row.owner != owner and row.expires_at is not None and row.expires_at > now:
                return None
            if row.owner != owner:
                row.token += 1
            row.owner, row.expires_at = owner, now + lease
            return Claim(resource, owner, row.token, row.expires_at)

    def renew(self, claim: Claim, lease: timedelta) -> Claim | None:
        now = self._clock()
        with self._lock:
            row = self._rows.get(resource := claim.resource)
            if row is None or not _current(row, claim, now):
                return None
            row.expires_at = now + lease
            return Claim(resource, claim.owner, claim.token, row.expires_at)

    def release(self, claim: Claim) -> None:
        with self._lock:
            row = self._rows.get(claim.resource)
            if row is not None and (row.owner, row.token) == (claim.owner, claim.token):
                row.owner, row.expires_at = "", None

    def holds(self, claim: Claim) -> bool:
        now = self._clock()
        with self._lock:
            row = self._rows.get(claim.resource)
            return row is not None and _current(row, claim, now)

    def done(self, claim: Claim, evidence: Mapping[str, str]) -> bool:
        now = self._clock()
        with self._lock:
            row = self._rows.get(claim.resource)
            if row is None or not _current(row, claim, now):
                return False
            row.done = {
                **evidence,
                "done_at": now.isoformat(),
                "owner": claim.owner,
                "token": str(claim.token),
            }
            return True

    def fenced(self, claim: Claim, write: Callable[[], None]) -> bool:
        """Run ``write`` only while ``claim`` is current, under the same lock: a fenced write in memory."""
        now = self._clock()
        with self._lock:
            row = self._rows.get(claim.resource)
            if row is None or not _current(row, claim, now):
                return False
            write()
            return True

    def last_done(self, resource: str) -> Mapping[str, str] | None:
        with self._lock:
            row = self._rows.get(resource)
            return dict(row.done) if row is not None and row.done else None


def _current(row: _Row, claim: Claim, now: datetime) -> bool:
    return (
        (row.owner, row.token) == (claim.owner, claim.token)
        and row.expires_at is not None
        and row.expires_at > now
    )
