"""In-memory adapters for write models (local stand-ins; DynamoDB in the AWS phase)."""

from __future__ import annotations

import threading
from collections.abc import Sequence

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
