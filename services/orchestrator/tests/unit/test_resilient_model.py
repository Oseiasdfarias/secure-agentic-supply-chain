"""P06: the model is retried on transient errors, then the reserve takes over; each step is in the trace."""

import asyncio

import httpx
import pytest
from strands import Agent, tool
from strands.models import Model

from supplychain.orchestrator.adapters.resilient_model import ResilientModel
from supplychain.orchestrator.application.resilience import Backoff, Breakers, CircuitBreaker, collect_events
from supplychain.security.guardrails.model import TraceEvent


def status_error(code: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://ollama/api/chat")
    return httpx.HTTPStatusError("e", request=request, response=httpx.Response(code, request=request))


def text_events(text: str):
    return [
        {"messageStart": {"role": "assistant"}},
        {"contentBlockDelta": {"delta": {"text": text}}},
        {"contentBlockStop": {}},
        {"messageStop": {"stopReason": "end_turn"}},
        {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2}, "metrics": {}}},
    ]


def tool_events(name: str):
    return [
        {"messageStart": {"role": "assistant"}},
        {"contentBlockStart": {"start": {"toolUse": {"toolUseId": "t1", "name": name}}}},
        {"contentBlockDelta": {"delta": {"toolUse": {"input": "{}"}}}},
        {"contentBlockStop": {}},
        {"messageStop": {"stopReason": "tool_use"}},
        {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2}, "metrics": {}}},
    ]


class Scripted(Model):
    """Each call takes the next step: a list of events to stream, or an error to raise (``fail_after``
    events in, 0 meaning before the first one)."""

    def __init__(self, *steps, fail_after: int = 0) -> None:
        self.steps = list(steps)
        self.calls = 0
        self.fail_after = fail_after

    def update_config(self, **_: object) -> None: ...

    def get_config(self) -> dict[str, object]:
        return {}

    def structured_output(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError

    async def stream(self, messages, *args, **kwargs):  # type: ignore[override]
        self.calls += 1
        step = self.steps.pop(0)
        if isinstance(step, BaseException):
            for event in text_events("partial ")[: self.fail_after]:
                yield event
            raise step
        for event in step:
            yield event


def resilient(primary, fallback=None, attempts=3, threshold=5):
    async def no_sleep(_: float) -> None: ...

    return ResilientModel(
        ("qwen2.5:3b", primary),
        ("aya-expanse:8b", fallback) if fallback else None,
        Backoff(attempts=attempts),
        Breakers(lambda: CircuitBreaker(failure_threshold=threshold, reset_after_s=30)),
        sleep=no_sleep,
    )


async def drain(model: Model) -> list[dict]:
    return [e async for e in model.stream([{"role": "user", "content": [{"text": "hi"}]}])]


def run(model: Model) -> tuple[list[dict], list[TraceEvent]]:
    with collect_events() as events:
        streamed = asyncio.run(drain(model))
    return streamed, events


def test_a_transient_error_is_retried_and_recorded():
    primary = Scripted(status_error(503), text_events("ok"))
    streamed, events = run(resilient(primary))
    assert streamed == text_events("ok")
    assert primary.calls == 2
    assert events == [TraceEvent("model", "retried", "qwen2.5:3b attempt 2")]


def test_a_client_error_is_not_retried_nor_handed_to_the_reserve():
    primary, reserve = Scripted(status_error(400)), Scripted(text_events("never"))
    with pytest.raises(httpx.HTTPStatusError):
        run(resilient(primary, reserve))
    assert (primary.calls, reserve.calls) == (1, 0)


def test_after_the_retries_the_reserve_answers():
    primary = Scripted(*[httpx.ConnectError("refused")] * 3)
    streamed, events = run(resilient(primary, Scripted(text_events("from the reserve"))))
    assert streamed == text_events("from the reserve")
    assert events[-1] == TraceEvent("model", "fallback", "qwen2.5:3b → aya-expanse:8b")
    assert [e.action for e in events].count("retried") == 2


def test_a_failure_after_the_first_event_is_never_replayed():
    primary = Scripted(status_error(503), text_events("never"), fail_after=2)
    with pytest.raises(httpx.HTTPStatusError):
        run(resilient(primary, Scripted(text_events("never either"))))
    assert primary.calls == 1  # half an answer was streamed: replaying it would duplicate text


def test_an_open_circuit_skips_the_primary():
    primary = Scripted(httpx.ConnectError("down"), text_events("unused"))
    model = resilient(primary, Scripted(text_events("a"), text_events("b")), attempts=1, threshold=1)
    run(model)  # the primary fails once: its circuit opens
    _, events = run(model)
    assert primary.calls == 1
    assert TraceEvent("model", "circuit_open", "qwen2.5:3b") in events


def test_without_a_reserve_the_last_error_propagates():
    primary = Scripted(*[status_error(503)] * 3)
    with pytest.raises(httpx.HTTPStatusError):
        run(resilient(primary))


def test_the_primary_drops_mid_loop_and_the_reserve_finishes_the_answer():
    """Review focus 1: the first model call asks for a tool; the second one fails; the reserve answers."""

    @tool
    def stock(sku: str = "SKU-0013") -> str:
        """Units in stock of a SKU."""
        return "120"

    primary = Scripted(tool_events("stock"), *[status_error(503)] * 3)
    model = resilient(primary, Scripted(text_events("SKU-0013 has 120 units.")))
    agent = Agent(model=model, tools=[stock], callback_handler=None, retry_strategy=None)
    with collect_events() as events:
        result = agent("How many units of SKU-0013?")
    assert str(result).strip() == "SKU-0013 has 120 units."
    assert TraceEvent("model", "fallback", "qwen2.5:3b → aya-expanse:8b") in events


def test_a_cancelled_trial_does_not_lock_the_model_out():
    primary = Scripted(httpx.ConnectError("down"), asyncio.CancelledError(), text_events("back"))
    breakers = Breakers(lambda: CircuitBreaker(failure_threshold=1, reset_after_s=0))
    model = ResilientModel(("qwen2.5:3b", primary), None, Backoff(attempts=1), breakers)
    with pytest.raises(httpx.ConnectError):
        run(model)  # the circuit opens; with reset_after_s=0 the next call is a half-open trial
    with pytest.raises(asyncio.CancelledError):
        run(model)  # the trial is cancelled mid-call
    streamed, _ = run(model)
    assert streamed == text_events("back")
