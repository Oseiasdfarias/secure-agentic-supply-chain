"""In-memory adapters for write models (local stand-ins; DynamoDB in the AWS phase)."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from datetime import datetime

from supplychain.domain.approval import Decision, PendingAction
from supplychain.domain.procurement import ReorderRequest


class InMemoryReorderLog:
    """Reorder requests for the lifetime of the process. Thread-safe (tools run in a thread pool)."""

    def __init__(self) -> None:
        self._rows: list[ReorderRequest] = []
        self._lock = threading.Lock()

    def add(self, request: ReorderRequest) -> None:
        with self._lock:
            self._rows.append(request)

    def all(self) -> Sequence[ReorderRequest]:
        with self._lock:
            return list(self._rows)


class InMemoryPendingActions:
    """Pending actions for the lifetime of the process; expiry is checked against ``clock``. Thread-safe."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._actions: dict[str, PendingAction] = {}
        self._decisions: dict[str, tuple[Decision, str]] = {}
        self._lock = threading.Lock()

    def add(self, action: PendingAction) -> None:
        with self._lock:
            self._actions[action.id] = action

    def get(self, action_id: str) -> PendingAction | None:
        with self._lock:
            action = self._actions.get(action_id)
            if action is None or action.expired(self._clock()):
                return None
            return action

    def pending(self) -> Sequence[PendingAction]:
        now = self._clock()
        with self._lock:
            live = [a for a in self._actions.values() if not a.expired(now) and a.id not in self._decisions]
        return sorted(live, key=lambda a: a.created_at)

    def decide(self, action_id: str, decision: Decision, by: str) -> bool:
        with self._lock:
            action = self._actions.get(action_id)
            if action is None or action.expired(self._clock()) or action_id in self._decisions:
                return False
            self._decisions[action_id] = (decision, by)
            return True

    def undecide(self, action_id: str) -> None:
        with self._lock:
            self._decisions.pop(action_id, None)
