"""Inbound auth of the orchestrator: bearer token required on /invocations, /ping stays open."""

import pytest
from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier, pseudonymizer
from starlette.testclient import TestClient

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.application.use_cases import AnswerQuestion


def app_with(agent: FakeChatAgent) -> TestClient:
    return TestClient(build_app(AnswerQuestion(agent, pseudonymizer()), FakeTokenVerifier()))


def test_ping_is_open():
    assert app_with(FakeChatAgent()).get("/ping").status_code == 200


def test_missing_token_is_401():
    response = app_with(FakeChatAgent()).post("/invocations", json={"prompt": "hi"})
    assert response.status_code == 401
    assert response.json() == {"error": "unauthorized"}


@pytest.mark.parametrize(
    ("header", "status"),
    [
        ("Bearer analyst-token", 200),
        ("bearer analyst-token", 200),
        ("Bearer   analyst-token  ", 200),
        ("Basic YWJjOmRlZg==", 401),
        ("Bearer analyst-token extra", 401),
        ("Bearer", 401),
        ("", 401),
        ("Bearer forged", 401),
    ],
)
def test_authorization_header_variants(header, status):
    response = app_with(FakeChatAgent()).post(
        "/invocations", json={"prompt": "hi"}, headers={"Authorization": header}
    )
    assert response.status_code == status


def test_token_without_read_scope_is_403():
    response = app_with(FakeChatAgent()).post(
        "/invocations", json={"prompt": "hi"}, headers={"Authorization": "Bearer no-scope-token"}
    )
    assert response.status_code == 403
    assert response.json() == {"error": "forbidden"}


def test_agent_receives_the_callers_token():
    agent = FakeChatAgent()
    app_with(agent).post(
        "/invocations", json={"prompt": "hi"}, headers={"Authorization": "Bearer analyst-token"}
    )
    assert [c.token for c in agent.credentials] == ["analyst-token"]


def test_token_not_logged(caplog):
    agent = FakeChatAgent(error=RuntimeError("boom"))
    with caplog.at_level("DEBUG"):
        app_with(agent).post(
            "/invocations", json={"prompt": "hi"}, headers={"Authorization": "Bearer analyst-token"}
        )
        app_with(agent).post(
            "/invocations", json={"prompt": "hi"}, headers={"Authorization": "Bearer forged"}
        )
    assert "analyst-token" not in caplog.text
    assert "forged" not in caplog.text


def test_websocket_is_refused_by_policy():
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc, app_with(FakeChatAgent()).websocket_connect("/ws") as ws:
        ws.receive_text()
    assert exc.value.code == 1008  # policy violation from our middleware, not a missing handler


@pytest.mark.anyio
async def test_middleware_verifies_off_the_event_loop():
    import time

    import anyio
    from orchestrator_fakes import PRINCIPALS

    from supplychain.orchestrator.adapters.auth_middleware import BearerAuthMiddleware

    class SlowVerifier:
        def verify(self, token):
            time.sleep(0.5)
            return PRINCIPALS["analyst-token"]

    async def app(scope, receive, send):
        pass

    middleware = BearerAuthMiddleware(app, SlowVerifier())
    scope = {"type": "http", "path": "/invocations", "headers": [(b"authorization", b"Bearer analyst-token")]}
    ticks = 0

    async def ticker():
        nonlocal ticks
        for _ in range(10):
            await anyio.sleep(0.05)
            ticks += 1

    async def noop_receive():
        return {"type": "http.request", "body": b""}

    async def noop_send(message):
        pass

    async with anyio.create_task_group() as tg:
        tg.start_soon(ticker)
        await middleware(scope, noop_receive, noop_send)
        ticks_during_verification = ticks
    assert ticks_during_verification >= 5
