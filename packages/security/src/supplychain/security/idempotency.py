"""Idempotency keys (P12, ADR 0019): the first claim of a key wins, every later claim sees the winner's value.

Used where a retry or a redelivered message could repeat a side effect: the gateway's write tools and the
queue worker. ``claim`` is a set-if-absent with a TTL (``SET NX EX`` on Valkey), so two concurrent callers
never both win, across processes."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import redis

IDEMPOTENCY_TTL_SECONDS = 7 * 24 * 3600  # longer than any retry or redelivery window


class IdempotencyStore(Protocol):
    def claim(self, key: str, value: str) -> str | None:
        """Store ``value`` under ``key`` if nobody has: None for the winner, else the value already stored."""
        ...

    def forget(self, key: str) -> None:
        """Release a claim whose side effect failed, so a retry can run it."""
        ...


class InMemoryIdempotencyStore:
    def __init__(
        self, ttl_seconds: float = IDEMPOTENCY_TTL_SECONDS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._values: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def claim(self, key: str, value: str) -> str | None:
        now = self._clock()
        with self._lock:
            held = self._values.get(key)
            if held is not None and held[1] > now:
                return held[0]
            self._values[key] = (value, now + self._ttl)
            return None

    def forget(self, key: str) -> None:
        with self._lock:
            self._values.pop(key, None)


class ValkeyIdempotencyStore:
    def __init__(
        self, client: redis.Redis, ttl_seconds: int = IDEMPOTENCY_TTL_SECONDS, prefix: str = "idem"
    ) -> None:
        self._client = client
        self._ttl = ttl_seconds
        self._prefix = prefix

    def claim(self, key: str, value: str) -> str | None:
        name = f"{self._prefix}:{key}"
        if self._client.set(name, value, nx=True, ex=self._ttl):
            return None
        held = self._client.get(name)
        if held is None:  # expired between the two calls: try once more
            return self.claim(key, value)
        return held.decode() if isinstance(held, bytes) else str(held)

    def forget(self, key: str) -> None:
        self._client.delete(f"{self._prefix}:{key}")
