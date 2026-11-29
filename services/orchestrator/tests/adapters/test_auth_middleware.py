"""Inbound auth of the orchestrator: bearer token required on /invocations, /ping stays open."""

import pytest
from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier
from starlette.testclient import TestClient

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.application.use_cases import AnswerQuestion


def app_with(agent: FakeChatAgent) -> TestClient:
    return TestClient(build_app(AnswerQuestion(agent), FakeTokenVerifier()))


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
