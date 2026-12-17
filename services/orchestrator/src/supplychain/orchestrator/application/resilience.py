"""Resilience policies (P06, ADR 0020): pure, no I/O; the adapters apply them to the model, the gateway and
the knowledge-base specialist.

- **Retry** only what can succeed later: timeouts, dropped connections, 429 and 5xx. Never a 4xx: a bad
  request or a refused token fails the same way every time, and retrying would hide it.
- **Backoff** with full jitter, ``uniform(0, min(cap, base·2^n))``: clients that failed together do not
  retry together.
- **Circuit breaker** per dependency: after N consecutive failures, calls fail at once for a while instead of
  piling up behind a dead service; then one trial call decides whether to close it again.
- **Events**: adapters record what they did (a retry, a fallback, a degradation) on the current request,
  and the use case copies them into the security trace.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal

from supplychain.security.guardrails.model import TraceEvent

TRANSIENT_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
# Network failures by class name, so this layer needs no HTTP library: httpx, openai and strands names.
TRANSIENT_TYPES = frozenset(
    {
        "TimeoutException",
        "NetworkError",
        "RemoteProtocolError",
        "APITimeoutError",
        "APIConnectionError",
        "ModelThrottledException",
    }
)


def _status(error: BaseException) -> int | None:
    response = getattr(error, "response", None)
    code = getattr(response, "status_code", None) or getattr(error, "status_code", None)
    return code if isinstance(code, int) else None


def _chain(error: BaseException) -> Iterator[BaseException]:
    """The error, its causes and contexts, and the members of exception groups, each once."""
    seen: set[int] = set()
    stack = [error]
    while stack:
        e = stack.pop()
        if id(e) in seen:
            continue
        seen.add(id(e))
        yield e
        if isinstance(e, BaseExceptionGroup):
            stack.extend(e.exceptions)
        stack.extend(x for x in (e.__cause__, e.__context__) if x is not None)


def is_transient(error: BaseException) -> bool:
    """True if retrying may succeed. A client error (a 4xx but 408/425/429) anywhere in the chain wins."""
    transient = False
    for e in _chain(error):
        code = _status(e)
        if code is not None:
            if code in TRANSIENT_STATUS:
                transient = True
            elif 400 <= code < 500:  # noqa: PLR2004 - the 4xx range
                return False
        names = {cls.__name__ for cls in type(e).__mro__}
        if isinstance(e, TimeoutError | ConnectionError) or names & TRANSIENT_TYPES:
            transient = True
    return transient


def transient_failure(statuses: Sequence[int], error: BaseException) -> bool:
    """For a client that hides HTTP statuses in its exceptions (MCP): decide from what the server answered.
    429 and 5xx are transient, a 4xx is not. With no answer at all, the error decides: a refused connection
    or a timeout is transient, a request that never left (a bad URL) is not."""
    if any(400 <= s < 500 and s not in TRANSIENT_STATUS for s in statuses):  # noqa: PLR2004 - 4xx
        return False
    return any(s in TRANSIENT_STATUS for s in statuses) or is_transient(error)


@dataclass(frozen=True, slots=True)
class Backoff:
    attempts: int = 3  # total tries, the first one included
    base_s: float = 0.5
    cap_s: float = 4.0

    def delay(self, retry: int, rand: Callable[[], float]) -> float:
        """Seconds to wait before retry number ``retry`` (0-based): full jitter over the exponential cap."""
        return rand() * min(self.cap_s, self.base_s * 2.0**retry)


State = Literal["closed", "open", "half_open"]


class CircuitOpenError(Exception):
    def __init__(self, dependency: str) -> None:
        super().__init__(f"{dependency} circuit open")
        self.dependency = dependency


class CircuitBreaker:
    """closed → (N consecutive failures) → open → (reset_after_s) → half_open: one trial call →
    success: closed, failure: open again. Thread-safe: requests run in parallel."""

    def __init__(
        self,
        failure_threshold: int = 5,
        reset_after_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = failure_threshold
        self._reset_after = reset_after_s
        self._clock = clock
        self._failures = 0
        self._opened_at = 0.0
        self._state: State = "closed"
        self._trial_running = False
        self._lock = threading.Lock()

    @property
    def state(self) -> State:
        return self._state

    def allow(self) -> bool:
        with self._lock:
            if self._state == "closed":
                return True
            if self._state == "open" and self._clock() - self._opened_at >= self._reset_after:
                self._state = "half_open"
            if self._state == "half_open" and not self._trial_running:
                self._trial_running = True
                return True
            return False

    def success(self) -> None:
        with self._lock:
            self._failures = 0
            self._state = "closed"
            self._trial_running = False

    def release(self) -> None:
        """End a call that reported neither success nor failure (cancelled): a half-open breaker may then
        admit a new trial instead of waiting forever for this one. Call it in a ``finally``."""
        with self._lock:
            self._trial_running = False

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            self._trial_running = False
            if self._state == "half_open" or self._failures >= self._threshold:
                self._state = "open"
                self._opened_at = self._clock()


class Breakers:
    """One breaker per dependency name, shared by all requests of the process."""

    def __init__(self, factory: Callable[[], CircuitBreaker] = CircuitBreaker) -> None:
        self._factory = factory
        self._breakers: dict[str, CircuitBreaker] = {}
        self._lock = threading.Lock()

    def get(self, name: str) -> CircuitBreaker:
        with self._lock:
            if name not in self._breakers:
                self._breakers[name] = self._factory()
            return self._breakers[name]


_events: ContextVar[list[TraceEvent] | None] = ContextVar("resilience_events", default=None)


def record(event: TraceEvent) -> None:
    """Add an event to the current request's trace; outside a request (a test, a warm-up) it is dropped."""
    events = _events.get()
    if events is not None:
        events.append(event)


@contextmanager
def collect_events() -> Iterator[list[TraceEvent]]:
    """Events recorded inside the block, including from threads started with a copy of this context."""
    events: list[TraceEvent] = []
    token = _events.set(events)
    try:
        yield events
    finally:
        _events.reset(token)
