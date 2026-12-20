"""In-memory JobQueue and Results: the local stand-ins for Valkey Streams (and SQS on AWS). Thread-safe."""

from __future__ import annotations

import itertools
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from supplychain.orchestrator.adapters.memory_claims import InMemoryTaskClaims
from supplychain.orchestrator.application.claims import Claim
from supplychain.orchestrator.application.jobs import Delivery, Job


class InMemoryJobQueue:
    """A stream with one consumer group: a delivered entry stays pending, with owner and time, until acked."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._entries: list[tuple[str, Job]] = []
        self._next = 0  # first entry never delivered
        self._pending: dict[str, tuple[Job, str, float]] = {}  # receipt -> (job, consumer, delivered at)
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def publish(self, job: Job) -> str:
        with self._lock:
            receipt = f"{next(self._ids)}-0"
            self._entries.append((receipt, job))
            return receipt

    def receive(self, consumer: str, count: int, block_ms: int = 0) -> Sequence[Delivery]:
        with self._lock:
            batch = self._entries[self._next : self._next + count]
            self._next += len(batch)
            now = self._clock()
            for receipt, job in batch:
                self._pending[receipt] = (job, consumer, now)
            return [Delivery(job, receipt) for receipt, job in batch]

    def reclaim(self, consumer: str, min_idle_ms: int, count: int) -> Sequence[Delivery]:
        with self._lock:
            now = self._clock()
            stale = [
                (r, job) for r, (job, _, at) in self._pending.items() if (now - at) * 1000 >= min_idle_ms
            ][:count]
            for receipt, job in stale:
                self._pending[receipt] = (job, consumer, now)
            return [Delivery(job, receipt) for receipt, job in stale]

    def touch(self, consumer: str, deliveries: Sequence[Delivery]) -> None:
        with self._lock:
            now = self._clock()
            for d in deliveries:
                held = self._pending.get(d.receipt)
                if held is not None and held[1] == consumer:
                    self._pending[d.receipt] = (held[0], consumer, now)

    def release(self, consumer: str, deliveries: Sequence[Delivery]) -> None:
        with self._lock:
            for d in deliveries:
                held = self._pending.get(d.receipt)
                if held is not None and held[1] == consumer:  # idle "forever": any reclaim takes it
                    self._pending[d.receipt] = (held[0], consumer, float("-inf"))

    def ack(self, delivery: Delivery) -> None:
        with self._lock:
            self._pending.pop(delivery.receipt, None)
            at = next((i for i, (r, _) in enumerate(self._entries) if r == delivery.receipt), None)
            if at is not None:  # XDEL: the entry, and the token it carries, is gone
                del self._entries[at]
                self._next -= at < self._next

    def stored(self) -> int:
        with self._lock:
            return len(self._entries)

    def unacked(self) -> int:
        with self._lock:
            return len(self._pending)


class InMemoryResults:
    """Results; with ``claims``, a result fenced by a claim is stored only while that claim is current."""

    def __init__(self, claims: InMemoryTaskClaims | None = None) -> None:
        self._claims = claims
        self._results: dict[str, dict[str, Any]] = {}
        self._failures: dict[str, int] = {}
        self._lock = threading.Lock()

    def put(self, job_id: str, result: Mapping[str, Any], fence: Claim | None = None) -> bool:
        def store() -> None:
            with self._lock:
                self._results[job_id] = dict(result)

        if fence is None:
            store()
            return True
        if self._claims is None:
            raise ValueError("a fenced result needs the claims it is fenced by")
        return self._claims.fenced(fence, store)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._results.get(job_id)

    def failed(self, job_id: str) -> int:
        with self._lock:
            self._failures[job_id] = self._failures.get(job_id, 0) + 1
            return self._failures[job_id]
