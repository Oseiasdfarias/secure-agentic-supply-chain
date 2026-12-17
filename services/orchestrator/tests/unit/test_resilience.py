"""P06: retry only what can succeed later, and stop calling a dependency that keeps failing."""

import threading

import httpx
import pytest

from supplychain.orchestrator.application.resilience import (
    Backoff,
    Breakers,
    CircuitBreaker,
    collect_events,
    is_transient,
    record,
)
from supplychain.security.guardrails.model import TraceEvent


def status_error(code: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://x")
    return httpx.HTTPStatusError("e", request=request, response=httpx.Response(code, request=request))


@pytest.mark.parametrize("code", [408, 429, 500, 502, 503, 504])
def test_timeouts_throttling_and_server_errors_are_transient(code):
    assert is_transient(status_error(code))


@pytest.mark.parametrize("code", [400, 401, 403, 404, 422])
def test_client_errors_are_not_retried(code):
    assert not is_transient(status_error(code))


def test_network_failures_are_transient_even_when_wrapped():
    wrapped = RuntimeError("MCP session failed")
    wrapped.__cause__ = httpx.ConnectError("refused")
    assert is_transient(wrapped)
    assert is_transient(ExceptionGroup("tasks", [ValueError("x"), httpx.ReadTimeout("slow")]))
    assert is_transient(TimeoutError())


def test_a_client_error_anywhere_in_the_chain_wins():
    group = ExceptionGroup("tasks", [httpx.ConnectError("x"), status_error(401)])
    assert not is_transient(group)  # an auth failure must surface, not be retried away


def test_an_unknown_error_is_not_transient():
    assert not is_transient(ValueError("bad input"))


def test_full_jitter_stays_within_the_exponential_cap():
    b = Backoff(attempts=5, base_s=0.5, cap_s=4.0)
    assert [b.delay(n, lambda: 1.0) for n in range(5)] == [0.5, 1.0, 2.0, 4.0, 4.0]
    assert [b.delay(n, lambda: 0.0) for n in range(5)] == [0.0] * 5
    assert 0.0 <= b.delay(2, lambda: 0.37) <= 2.0


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_the_breaker_opens_after_consecutive_failures_and_recovers():
    clock = Clock()
    b = CircuitBreaker(failure_threshold=3, reset_after_s=30, clock=clock)
    for _ in range(2):
        assert b.allow()
        b.failure()
    b.success()  # a success resets the count: failures must be consecutive
    for _ in range(3):
        assert b.allow()
        b.failure()
    assert b.state == "open"
    assert not b.allow()
    clock.now = 30
    assert b.allow()  # one trial call
    assert b.state == "half_open"
    b.success()
    assert b.state == "closed"


def test_a_failed_trial_opens_the_circuit_again():
    clock = Clock()
    b = CircuitBreaker(failure_threshold=1, reset_after_s=10, clock=clock)
    b.allow()
    b.failure()
    clock.now = 10
    assert b.allow()
    b.failure()
    assert b.state == "open"
    clock.now = 15
    assert not b.allow()  # the wait starts again from the failed trial


def test_half_open_admits_a_single_trial_at_a_time():
    clock = Clock()
    b = CircuitBreaker(failure_threshold=1, reset_after_s=1, clock=clock)
    b.allow()
    b.failure()
    clock.now = 1
    admitted = []
    threads = [threading.Thread(target=lambda: admitted.append(b.allow())) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert admitted.count(True) == 1


def test_one_breaker_per_dependency():
    breakers = Breakers(lambda: CircuitBreaker(failure_threshold=1, reset_after_s=30))
    breakers.get("gateway").failure()
    assert breakers.get("gateway").state == "open"
    assert breakers.get("knowledge_base").state == "closed"
    assert breakers.get("gateway") is breakers.get("gateway")


def test_events_are_collected_per_request_and_ignored_outside_one():
    record(TraceEvent("model", "retried", "x"))  # no request in progress: dropped, never an error
    with collect_events() as events:
        record(TraceEvent("model", "retried", "primary attempt 2"))
    assert events == [TraceEvent("model", "retried", "primary attempt 2")]
    with collect_events() as second:
        pass
    assert second == []


def test_a_session_failure_is_classified_by_what_the_server_answered():
    from supplychain.orchestrator.application.resilience import transient_failure

    masked = RuntimeError("Server returned an error response")  # MCP hides the status in the exception
    assert transient_failure([503], masked)
    assert transient_failure([429], masked)
    assert not transient_failure([401], masked)
    assert not transient_failure([503, 403], masked)
    refused = RuntimeError("init failed")
    refused.__cause__ = httpx.ConnectError("refused")
    assert transient_failure([], refused)  # no answer at all: refused, reset or timed out
    assert not transient_failure([], ValueError("bad url"))  # no answer because the request never left
    assert not transient_failure([200], ValueError("protocol"))  # it answered fine; something else broke


def test_a_trial_that_never_reports_back_is_released():
    """A cancelled trial (the budget's timer, a shutdown) must not leave the breaker half-open forever."""
    clock = Clock()
    b = CircuitBreaker(failure_threshold=1, reset_after_s=1, clock=clock)
    b.allow()
    b.failure()
    clock.now = 1
    assert b.allow()
    b.release()  # neither success nor failure: the call was cancelled
    assert b.allow()  # a new trial is admitted
    b.release()
    b.release()  # idempotent, and harmless when closed
    b.success()
    b.release()
    assert b.state == "closed"
