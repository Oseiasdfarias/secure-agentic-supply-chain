"""P06 across services: opening the MCP session with the real gateway is retried on 5xx, never on 401, and an
open circuit fails fast without calling the gateway at all."""

import pytest
from gateway_server import DATA, FakeTokenVerifier, passthrough_pseudonymizer, running
from strands.models import Model

from supplychain.orchestrator.adapters.strands_agent import AgentOptions, StrandsChatAgent
from supplychain.orchestrator.application.memory import AgentContext
from supplychain.orchestrator.application.resilience import (
    Backoff,
    Breakers,
    CircuitBreaker,
    CircuitOpenError,
    collect_events,
)
from supplychain.security.auth.model import Credentials
from supplychain.security.guardrails.model import TraceEvent
from supplychain.tools_gateway.main import Settings, build


class Answers(Model):
    def update_config(self, **_: object) -> None: ...

    def get_config(self) -> dict[str, object]:
        return {}

    def structured_output(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError

    async def stream(self, messages, *args, **kwargs):  # type: ignore[override]
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockDelta": {"delta": {"text": "fine"}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "end_turn"}}


class FailFirst:
    """ASGI wrapper: the first ``n`` POSTs get a 503, as from an overloaded or restarting gateway."""

    def __init__(self, app, n: int) -> None:
        self.app, self.left, self.requests = app, n, 0

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST":
            self.requests += 1
            if self.left > 0:
                self.left -= 1
                await send({"type": "http.response.start", "status": 503, "headers": []})
                await send({"type": "http.response.body", "body": b"busy"})
                return
        await self.app(scope, receive, send)


def agent(url: str, breakers: Breakers) -> StrandsChatAgent:
    options = AgentOptions(backoff=Backoff(attempts=3, base_s=0.01), breakers=breakers, startup_timeout=5)
    return StrandsChatAgent(Answers(), f"{url}/mcp", options=options)


def gateway_app():
    return build(
        Settings(data_dir=DATA), verifier=FakeTokenVerifier(), pseudonymizer=passthrough_pseudonymizer()
    ).app


def test_a_busy_gateway_is_retried_and_the_retry_is_traced():
    app = FailFirst(gateway_app(), n=2)
    with running(app) as url, collect_events() as events:
        text = agent(url, Breakers()).answer("hi", Credentials("analyst-token"), AgentContext())
    assert text == "fine"
    retries = [e for e in events if e.layer == "gateway"]  # one session start may send several POSTs
    assert retries
    assert retries[0] == TraceEvent("gateway", "retried", "attempt 2")


def test_a_refused_token_is_not_retried():
    app = FailFirst(gateway_app(), n=0)
    breakers = Breakers()
    with (
        running(app) as url,
        collect_events() as events,
        pytest.raises(Exception),  # noqa: B017, PT011 - whatever MCP wraps the 401 in
    ):
        agent(url, breakers).answer("hi", Credentials("unknown-token"), AgentContext())
    assert events == []  # no retry
    assert breakers.get("gateway").state == "closed"  # the gateway answered: it is not down


def test_an_open_circuit_fails_fast_without_calling_the_gateway():
    app = FailFirst(gateway_app(), n=99)
    breakers = Breakers(lambda: CircuitBreaker(failure_threshold=3, reset_after_s=60))
    with running(app) as url:
        with pytest.raises(Exception):  # noqa: B017, PT011
            agent(url, breakers).answer("hi", Credentials("analyst-token"), AgentContext())
        seen = app.requests
        with collect_events() as events, pytest.raises(CircuitOpenError):
            agent(url, breakers).answer("hi", Credentials("analyst-token"), AgentContext())
    assert app.requests == seen
    assert TraceEvent("gateway", "circuit_open", "tools gateway") in events


def test_a_gateway_that_is_not_listening_is_retried():
    from gateway_server import free_port

    url = f"http://127.0.0.1:{free_port()}"  # nothing listens there
    with collect_events() as events, pytest.raises(Exception):  # noqa: B017, PT011
        agent(url, Breakers()).answer("hi", Credentials("analyst-token"), AgentContext())
    assert [e.action for e in events if e.layer == "gateway"] == ["retried", "retried"]
