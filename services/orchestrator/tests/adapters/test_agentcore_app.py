from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier, pseudonymizer
from starlette.testclient import TestClient

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.application.use_cases import AnswerQuestion

AUTH = {"Authorization": "Bearer analyst-token"}


def client(agent: FakeChatAgent) -> TestClient:
    return TestClient(build_app(AnswerQuestion(agent, pseudonymizer()), FakeTokenVerifier()), headers=AUTH)


def test_ping():
    assert client(FakeChatAgent()).get("/ping").status_code == 200


def test_invocation_returns_result():
    response = client(FakeChatAgent("42 units")).post("/invocations", json={"prompt": "stock of SKU-0001?"})
    assert response.status_code == 200
    assert response.json() == {"result": "42 units", "pii": {}}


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


def test_non_object_body_returns_safe_error():
    c = client(FakeChatAgent())
    for body in ([1, 2], "hello", 5):  # an empty body is rejected by the SDK itself with a safe 400
        response = c.post("/invocations", json=body)
        assert response.status_code == 200, body
        assert response.json() == {"error": "expected a JSON object with a prompt"}


def test_agent_failure_is_logged_without_the_prompt(caplog):
    c = client(FakeChatAgent(error=TimeoutError("model timed out")))
    with caplog.at_level("ERROR"):
        c.post("/invocations", json={"prompt": "secret question about CPF 529.982.247-25"})
    records = [r for r in caplog.records if "agent unavailable" in r.getMessage()]
    assert records, "a failure must leave a log record"
    logged = records[0].getMessage() + str(records[0].exc_info)
    assert "TimeoutError" in logged
    assert "529.982.247-25" not in logged


def test_security_layer_down_returns_safe_error():
    from orchestrator_fakes import DownVault

    app = build_app(AnswerQuestion(FakeChatAgent(), pseudonymizer(DownVault())), FakeTokenVerifier())
    body = TestClient(app, headers=AUTH).post("/invocations", json={"prompt": "CPF 529.982.247-25"}).json()
    assert body == {"error": "security layer unavailable"}


def test_pii_counts_are_reported():
    body = client(FakeChatAgent("ok")).post("/invocations", json={"prompt": "CPF 529.982.247-25"}).json()
    assert body == {"result": "ok", "pii": {"CPF": 1}}
