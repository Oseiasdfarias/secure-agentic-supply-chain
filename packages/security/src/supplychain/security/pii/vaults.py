"""In-memory pseudonym vault (tests and single-process demos). Same contract as the Valkey vault."""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable

from supplychain.security.pii.canonical import canonical
from supplychain.security.pii.model import PiiType


class InMemoryVault:
    def __init__(self, ttl_seconds: float | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._epoch = secrets.token_hex(16)
        self._forward: dict[tuple[str, PiiType, str], tuple[str, float]] = {}
        self._reverse: dict[tuple[str, str], tuple[str, float]] = {}
        self._sequence: dict[tuple[str, PiiType], int] = {}

    def epoch(self) -> str:
        return self._epoch

    def _expiry(self) -> float:
        return self._clock() + self._ttl if self._ttl is not None else float("inf")

    def tokenize(self, actor: str, kind: PiiType, value: str) -> str:
        value = canonical(kind, value)
        with self._lock:
            key = (actor, kind, value)
            known = self._forward.get(key)
            if known and known[1] > self._clock():
                token = known[0]
            else:
                n = self._sequence.get((actor, kind), 0) + 1
                self._sequence[(actor, kind)] = n
                token = f"<{kind.value}_{n}>"
            expiry = self._expiry()  # use refreshes the TTL
            self._forward[key] = (token, expiry)
            self._reverse[(actor, token)] = (value, expiry)
            return token

    def lookup(self, actor: str, kind: PiiType, value: str) -> str | None:
        with self._lock:
            known = self._forward.get((actor, kind, canonical(kind, value)))
            return known[0] if known is not None and known[1] > self._clock() else None

    def erase(self, actor: str, kind: PiiType, value: str) -> bool:
        with self._lock:
            known = self._forward.pop((actor, kind, canonical(kind, value)), None)
            if known is None or known[1] <= self._clock():
                return False
            self._reverse.pop((actor, known[0]), None)
            return True

    def resolve(self, actor: str, token: str) -> str | None:
        with self._lock:
            entry = self._reverse.get((actor, token))
            if entry is None or entry[1] <= self._clock():
                return None
            return entry[0]
