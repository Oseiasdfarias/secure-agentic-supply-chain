from orchestrator_fakes import FakeChatAgent
from starlette.testclient import TestClient

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.application.use_cases import AnswerQuestion


def client(agent: FakeChatAgent) -> TestClient:
    return TestClient(build_app(AnswerQuestion(agent)))


def test_ping():
    assert client(FakeChatAgent()).get("/ping").status_code == 200


def test_invocation_returns_result():
    response = client(FakeChatAgent("42 units")).post("/invocations", json={"prompt": "stock of SKU-0001?"})
    assert response.status_code == 200
    assert response.json() == {"result": "42 units"}


def test_invocation_validation():
    c = client(FakeChatAgent())
    assert c.post("/invocations", json={"prompt": ""}).json() == {"error": "empty prompt"}
    assert c.post("/invocations", json={}).json() == {"error": "empty prompt"}
    assert c.post("/invocations", json={"prompt": "x" * 4001}).json() == {"error": "prompt too long"}


def test_gateway_unreachable_returns_error_payload():
    c = client(FakeChatAgent(error=ConnectionError("connection refused to 10.0.0.5")))
    body = c.post("/invocations", json={"prompt": "hi"}).json()
    assert body == {"error": "tools or model unavailable"}
    assert "10.0.0.5" not in str(body)
