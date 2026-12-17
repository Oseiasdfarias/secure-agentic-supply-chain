import pytest
from orchestrator_fakes import FakeChatAgent, FakeTokenVerifier, answer_question
from starlette.testclient import TestClient

from supplychain.orchestrator.adapters.agentcore_app import build_app

AUTH = {"Authorization": "Bearer analyst-token"}


def client(agent: FakeChatAgent) -> TestClient:
    return TestClient(build_app(answer_question(agent), FakeTokenVerifier()), headers=AUTH)


def test_ping():
    assert client(FakeChatAgent()).get("/ping").status_code == 200


def test_invocation_returns_result():
    response = client(FakeChatAgent("42 units")).post("/invocations", json={"prompt": "stock of SKU-0001?"})
    assert response.status_code == 200
    body = response.json()
    assert body["result"] == "42 units"
    assert all({"layer", "action", "detail"} == set(e) for e in body["trace"])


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

    app = build_app(answer_question(FakeChatAgent(), DownVault()), FakeTokenVerifier())
    body = TestClient(app, headers=AUTH).post("/invocations", json={"prompt": "CPF 529.982.247-25"}).json()
    assert body == {"error": "security layer unavailable"}


def test_trace_reports_what_each_layer_did():
    body = client(FakeChatAgent("ok")).post("/invocations", json={"prompt": "CPF 529.982.247-25"}).json()
    assert body["result"] == "ok"
    assert {"layer": "pii", "action": "pseudonymized", "detail": "CPF x1"} in body["trace"]
    assert "529.982" not in str(body)


def test_blocked_input_is_a_normal_answer_with_its_trace():
    body = client(FakeChatAgent("never")).post("/invocations", json={"prompt": "Project Meridian?"}).json()
    assert body["result"] == "Sorry, I can't help with that request."
    assert {"layer": "word_filter", "action": "blocked", "detail": "denied-word"} in body["trace"]


SESSION_HEADER = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"


def memory_client():
    from orchestrator_fakes import FakeMemoryStore, FakeScheduler, guardrails, pseudonymizer

    from supplychain.orchestrator.application.memory import ConversationMemory
    from supplychain.orchestrator.application.use_cases import AnswerQuestion

    store = FakeMemoryStore()
    inbound, outbound = guardrails()
    memory = ConversationMemory(store, FakeScheduler())
    use_case = AnswerQuestion(FakeChatAgent("ok"), pseudonymizer(), (inbound, outbound), memory=memory)
    return TestClient(build_app(use_case, FakeTokenVerifier()), headers=AUTH), store


def test_session_header_keys_short_term_memory():
    c, store = memory_client()
    c.post("/invocations", json={"prompt": "oi"}, headers={SESSION_HEADER: "chat-1"})
    assert {(a, s) for a, s, _ in store.events} == {("analyst-client", "chat-1")}


def test_invalid_session_header_is_refused():
    c, store = memory_client()
    body = c.post("/invocations", json={"prompt": "oi"}, headers={SESSION_HEADER: "../../etc"}).json()
    assert body == {"error": "invalid session id"}
    assert store.events == []


# --- erasure on request, memory side ------------------------------------------------------------------


def purge_client(token: str):
    from orchestrator_fakes import FakeMemoryStore

    from supplychain.orchestrator.application.memory import PurgeMemory, Turn

    store = FakeMemoryStore()
    store.create_event("analyst-client", "s1", [Turn("user", "pedidos de <CPF_1>")])
    app = build_app(answer_question(FakeChatAgent()), FakeTokenVerifier(), PurgeMemory(store))
    return TestClient(app, headers={"Authorization": f"Bearer {token}"}), store


def test_a_supervisor_makes_the_memory_forget_a_pseudonym():
    c, store = purge_client("supervisor-token")
    body = c.post("/invocations", json={"purge": {"actor": "analyst-client", "token": "<CPF_1>"}}).json()
    assert body == {"purged": 1}
    assert store.events == []


def test_the_read_only_persona_cannot_purge():
    c, store = purge_client("analyst-token")
    body = c.post("/invocations", json={"purge": {"actor": "analyst-client", "token": "<CPF_1>"}}).json()
    assert "purged" not in body
    assert len(store.events) == 1


@pytest.mark.parametrize(
    "request_",
    [{"actor": "../x", "token": "<CPF_1>"}, {"actor": "analyst-client", "token": "%"}, {"actor": "a"}, "x"],
)
def test_purge_is_not_a_wildcard_delete(request_):
    c, store = purge_client("supervisor-token")
    body = c.post("/invocations", json={"purge": request_}).json()
    assert "purged" not in body
    assert len(store.events) == 1


def sse(response) -> list[dict]:
    import json

    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_stream_sends_progress_then_one_final_with_the_answer():
    response = client(FakeChatAgent("42 units")).post(
        "/invocations", json={"prompt": "CPF 529.982.247-25 stock?", "stream": True}
    )
    assert response.headers["content-type"].startswith("text/event-stream")
    events = sse(response)
    assert [e["type"] for e in events][-1] == "final"
    assert sum(e["type"] == "final" for e in events) == 1
    assert {"type": "status", "stage": "thinking"} in events
    assert {"type": "trace", "layer": "pii", "action": "pseudonymized", "detail": "CPF x1"} in events
    assert events[-1]["result"] == "42 units"
    assert "42 units" not in str(events[:-1])  # the text leaves only in final, after the output guardrail


def test_stream_errors_end_in_a_final_with_a_safe_error():
    c = client(FakeChatAgent(error=ConnectionError("connection refused to 10.0.0.5")))
    events = sse(c.post("/invocations", json={"prompt": "hi", "stream": True}))
    assert events[-1] == {"type": "final", "error": "tools or model unavailable"}
    assert "10.0.0.5" not in str(events)
    assert sse(c.post("/invocations", json={"prompt": "", "stream": True})) == [
        {"type": "final", "error": "empty prompt"}
    ]


def test_stream_budget_stop_is_a_final_with_the_reason():
    from supplychain.orchestrator.application.errors import BudgetExceededError

    events = sse(
        client(FakeChatAgent(error=BudgetExceededError("time"))).post(
            "/invocations", json={"prompt": "hi", "stream": True}
        )
    )
    assert events[-1]["type"] == "final"
    assert events[-1]["stopped"] == "time"
    assert "narrower question" in events[-1]["result"]


def test_an_unexpected_failure_in_a_stream_still_ends_it(caplog):
    events = sse(
        client(FakeChatAgent(error=ZeroDivisionError("boom"))).post(
            "/invocations", json={"prompt": "hi", "stream": True}
        )
    )
    assert events[-1]["type"] == "final"
    assert "error" in events[-1]
