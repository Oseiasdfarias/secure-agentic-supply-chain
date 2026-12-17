from orchestrator_fakes import FakeTokenVerifier
from starlette.testclient import TestClient

from supplychain.kb_specialist.main import Settings, create_app


def client() -> TestClient:
    return TestClient(create_app(Settings(), verifier=FakeTokenVerifier()))


def test_agent_card_is_public_and_names_the_skill():
    card = client().get("/.well-known/agent-card.json")
    assert card.status_code == 200
    body = card.json()
    assert any(w in body["name"].lower() for w in ("kb", "specialist", "knowledge"))  # the lab's naming rule
    assert any(s["id"] == "search_knowledge_base" for s in body["skills"])


def test_ping_is_public():
    assert client().get("/ping").status_code == 200


def test_a2a_requires_a_valid_token():
    rpc = {"jsonrpc": "2.0", "id": 1, "method": "message/send", "params": {}}
    c = client()
    assert c.post("/", json=rpc).status_code == 401
    assert c.post("/", json=rpc, headers={"Authorization": "Bearer bogus"}).status_code == 401
    assert c.post("/", json=rpc, headers={"Authorization": "Bearer no-scope-token"}).status_code == 403


def test_settings_follow_the_lab_names():
    s = Settings()
    assert s.knowledge_base_id == "bedrock-knowledge-base-index"
    assert s.embedding_model == "bge-m3"
    assert s.port == 9000


def test_the_app_continues_the_callers_trace():
    from supplychain.security.telemetry import TraceContextMiddleware

    app = create_app(Settings(), verifier=FakeTokenVerifier())
    assert any(m.cls is TraceContextMiddleware for m in app.user_middleware)
