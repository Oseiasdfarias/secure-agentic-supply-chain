import httpx
from bff_fakes import FakeOrchestrator, FakeTokens, FakeVerifier, vault_with
from fastapi.testclient import TestClient

from supplychain.bff.adapters.http_api import Features, Site, build_api
from supplychain.bff.adapters.keycloak_tokens import KeycloakTokens
from supplychain.bff.adapters.orchestrator_client import HttpOrchestrator
from supplychain.bff.application.model import Persona
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, Reveal
from supplychain.security.auth.model import Credentials

TEST_HOSTS = ("localhost", "127.0.0.1", "testserver")


def client(orchestrator=None, provider="ollama"):
    vault, token = vault_with()
    tokens = FakeTokens()
    api = build_api(
        Sessions(),
        Chat(tokens, orchestrator or FakeOrchestrator()),
        Reveal(tokens, FakeVerifier(), vault),
        Site(provider, allowed_hosts=TEST_HOSTS, persona_picker=True),
    )
    return TestClient(api), token


def start(c, persona):
    response = c.post("/api/sessions", json={"persona": persona})
    assert response.status_code == 200
    return response


def test_session_cookie_is_httponly_strict_and_holds_no_token():
    c, _ = client()
    cookie = start(c, "analyst").headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "token" not in cookie


def test_chat_needs_a_session():
    c, _ = client()
    assert c.post("/api/chat", json={"prompt": "oi"}).status_code == 401


def test_unknown_session_is_401():
    c, _ = client()
    c.cookies.set("sid", "forged")
    assert c.post("/api/chat", json={"prompt": "oi"}).status_code == 401


def test_chat_returns_result_and_trace():
    c, _ = client()
    start(c, "analyst")
    body = c.post("/api/chat", json={"prompt": "pedidos?"}).json()
    assert body["result"] == "Pedido de <PERSON_1>"
    assert body["trace"][0]["layer"] == "pii"


def test_session_persona_cannot_be_changed():
    orchestrator = FakeOrchestrator()
    c, token = client(orchestrator)
    start(c, "analyst")
    c.post("/api/chat", json={"prompt": "oi", "persona": "supervisor"})
    assert orchestrator.calls[0][1] == "analyst-token"
    assert c.post("/api/reveal", json={"token": token, "persona": "supervisor"}).status_code == 403


def test_supervisor_reveals_and_analyst_cannot():
    c, token = client()
    start(c, "supervisor")
    assert c.post("/api/reveal", json={"token": token}).json() == {"token": token, "value": "Júlia Vieira"}
    assert c.post("/api/reveal", json={"token": "<CPF_9>"}).status_code == 404
    c2, token2 = client()
    start(c2, "analyst")
    body = c2.post("/api/reveal", json={"token": token2})
    assert body.status_code == 403
    assert "Júlia" not in body.text


def test_orchestrator_down():
    c, _ = client(FakeOrchestrator(error=httpx.ConnectError("refused 10.0.0.5")))
    start(c, "analyst")
    response = c.post("/api/chat", json={"prompt": "oi"})
    assert response.status_code == 503
    assert response.json() == {"error": "agent unavailable"}


def test_config_flags_external_providers():
    assert client(provider="ollama")[0].get("/api/config").json() == {
        "provider": "ollama",
        "synthetic_only": False,
        "login": False,
        "persona_picker": True,
    }
    assert client(provider="openai")[0].get("/api/config").json()["synthetic_only"] is True


def test_unknown_persona_is_rejected():
    c, _ = client()
    assert c.post("/api/sessions", json={"persona": "admin"}).status_code == 422


def test_keycloak_tokens_are_cached_until_expiry():
    calls = []

    def handler(request):
        calls.append(request.content.decode())
        return httpx.Response(200, json={"access_token": f"t{len(calls)}", "expires_in": 300})

    tokens = KeycloakTokens(
        httpx.Client(transport=httpx.MockTransport(handler)), "http://kc/realms/s", {"analyst": "secret"}
    )
    assert tokens.credentials(Persona.ANALYST) == Credentials("t1")
    assert tokens.credentials(Persona.ANALYST) == Credentials("t1")
    assert len(calls) == 1
    assert "client_id=analyst-client" in calls[0]


def test_orchestrator_client_sends_token_and_session_header():
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, json={"result": "ok", "trace": []})

    orch = HttpOrchestrator(httpx.Client(transport=httpx.MockTransport(handler), base_url="http://o"))
    assert orch.ask("oi", Credentials("abc"), "sess-1") == {"result": "ok", "trace": []}
    assert seen["authorization"] == "Bearer abc"
    assert seen["x-amzn-bedrock-agentcore-runtime-session-id"] == "sess-1"


def test_vault_down_is_503_without_details():
    from supplychain.security.pii.errors import SecurityLayerUnavailableError

    class Down:
        def resolve(self, actor, token):
            raise SecurityLayerUnavailableError

    tokens = FakeTokens()
    api = build_api(
        Sessions(),
        Chat(tokens, FakeOrchestrator()),
        Reveal(tokens, FakeVerifier(), Down()),
        Site("ollama", allowed_hosts=TEST_HOSTS, persona_picker=True),
    )
    c = TestClient(api, raise_server_exceptions=False)
    start(c, "supervisor")
    response = c.post("/api/reveal", json={"token": "<PERSON_1>"})
    assert response.status_code == 503
    assert response.json() == {"detail": "vault unavailable"}


# --- M7 review fix pass ---------------------------------------------------------------------------------


def test_unknown_host_is_refused():  # DNS rebinding: a website resolving its own name to 127.0.0.1
    c, _ = client()
    assert (
        c.post("/api/sessions", json={"persona": "supervisor"}, headers={"Host": "evil.example"}).status_code
        == 400
    )


def test_cross_origin_posts_are_refused():
    c, _ = client()
    response = c.post(
        "/api/sessions", json={"persona": "supervisor"}, headers={"Origin": "http://evil.example"}
    )
    assert response.status_code == 403


def test_same_origin_posts_are_accepted():
    c, _ = client()
    assert (
        c.post(
            "/api/sessions", json={"persona": "analyst"}, headers={"Origin": "http://localhost:8088"}
        ).status_code
        == 200
    )


def test_reveal_is_rate_limited_and_misses_are_audited(caplog):
    caplog.set_level("INFO", logger="supplychain.audit")
    c, _ = client()
    start(c, "supervisor")
    codes = [c.post("/api/reveal", json={"token": f"<CPF_{i}>"}).status_code for i in range(40)]
    assert 429 in codes
    assert codes.count(404) <= 20
    assert "reveal miss" in caplog.text


def test_the_agent_session_id_is_not_the_cookie():
    orchestrator = FakeOrchestrator()
    c, _ = client(orchestrator)
    start(c, "analyst")
    c.post("/api/chat", json={"prompt": "oi"})
    sent = orchestrator.calls[0][2]
    assert sent != c.cookies.get("sid")
    assert len(sent) >= 32


def test_one_chat_at_a_time_per_session():
    import threading

    release = threading.Event()

    class Slow(FakeOrchestrator):
        def ask(self, prompt, credentials, session_id):
            release.wait(5)
            return super().ask(prompt, credentials, session_id)

    c, _ = client(Slow())
    start(c, "analyst")
    first = threading.Thread(target=lambda: c.post("/api/chat", json={"prompt": "1"}))
    first.start()
    import time

    time.sleep(0.3)
    second = c.post("/api/chat", json={"prompt": "2"})
    release.set()
    first.join()
    assert second.status_code == 429


def test_identity_provider_down_is_503_on_reveal():
    class Down(FakeTokens):
        def credentials(self, persona):
            raise httpx.ConnectError("keycloak down at 10.0.0.7")

    vault, token = vault_with()
    tokens = Down()
    api = build_api(
        Sessions(),
        Chat(tokens, FakeOrchestrator()),
        Reveal(tokens, FakeVerifier(), vault),
        Site("ollama", allowed_hosts=TEST_HOSTS, persona_picker=True),
    )
    c = TestClient(api, raise_server_exceptions=False)
    start(c, "supervisor")
    response = c.post("/api/reveal", json={"token": token})
    assert response.status_code == 503
    assert response.json() == {"detail": "identity provider unavailable"}


# --- erasure (LGPD Art. 18, VI) ------------------------------------------------------------------------


def erasure_client(vault=None):
    from supplychain.bff.application.use_cases import EraseSubject
    from supplychain.security.pii.model import PiiType
    from supplychain.security.pii.vaults import InMemoryVault

    if vault is None:
        vault = InMemoryVault()
        vault.tokenize("supervisor-client", PiiType.CPF, "529.982.247-25")
    tokens = FakeTokens()
    api = build_api(
        Sessions(),
        Chat(tokens, FakeOrchestrator()),
        Reveal(tokens, FakeVerifier(), vault),
        Site("ollama", allowed_hosts=TEST_HOSTS, persona_picker=True),
        Features(
            erase=EraseSubject(
                tokens, FakeVerifier(), vault, FakeOrchestrator(), ("analyst-client", "supervisor-client")
            )
        ),
    )
    return TestClient(api, raise_server_exceptions=False)


def test_supervisor_erases_a_cpf_and_gets_a_receipt():
    c = erasure_client()
    start(c, "supervisor")
    response = c.post("/api/erasures", json={"cpf": "529.982.247-25"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"receipt", "removed", "memory_removed"}
    assert body["removed"] == 1
    assert "529" not in response.text
    assert c.post("/api/reveal", json={"token": "<CPF_1>"}).status_code == 404


def test_erasure_needs_a_session_and_the_write_scope():
    c = erasure_client()
    assert c.post("/api/erasures", json={"cpf": "529.982.247-25"}).status_code == 401
    start(c, "analyst")
    assert c.post("/api/erasures", json={"cpf": "529.982.247-25"}).status_code == 403


def test_erasure_of_an_invalid_cpf_is_400_without_echo():
    c = erasure_client()
    start(c, "supervisor")
    response = c.post("/api/erasures", json={"cpf": "529.982.247-26"})
    assert response.status_code == 400
    assert "529" not in response.text


def test_erasure_with_the_vault_down_is_503():
    from supplychain.security.pii.errors import SecurityLayerUnavailableError

    class Down:
        def resolve(self, actor, token):
            raise SecurityLayerUnavailableError

        def lookup(self, actor, kind, value):
            raise SecurityLayerUnavailableError

        def erase(self, actor, kind, value):
            raise SecurityLayerUnavailableError

    c = erasure_client(Down())
    start(c, "supervisor")
    response = c.post("/api/erasures", json={"cpf": "529.982.247-25"})
    assert response.status_code == 503
    assert response.json() == {"detail": "vault unavailable"}


def test_erasures_are_rate_limited():
    c = erasure_client()
    start(c, "supervisor")
    codes = [c.post("/api/erasures", json={"cpf": "529.982.247-25"}).status_code for _ in range(15)]
    assert 429 in codes


def test_erasure_is_not_served_when_not_configured():
    c, _ = client()
    start(c, "supervisor")
    assert c.post("/api/erasures", json={"cpf": "529.982.247-25"}).status_code in (404, 405)


def test_erasure_with_the_memory_down_is_503_and_the_cpf_is_still_known():
    from supplychain.bff.application.use_cases import EraseSubject
    from supplychain.security.pii.model import PiiType
    from supplychain.security.pii.vaults import InMemoryVault

    vault = InMemoryVault()
    token = vault.tokenize("supervisor-client", PiiType.CPF, "529.982.247-25")
    tokens = FakeTokens()
    api = build_api(
        Sessions(),
        Chat(tokens, FakeOrchestrator()),
        Reveal(tokens, FakeVerifier(), vault),
        Site("ollama", allowed_hosts=TEST_HOSTS, persona_picker=True),
        Features(
            erase=EraseSubject(
                tokens,
                FakeVerifier(),
                vault,
                FakeOrchestrator(purge_error=OSError("down")),
                ("supervisor-client",),
            )
        ),
    )
    c = TestClient(api, raise_server_exceptions=False)
    start(c, "supervisor")
    response = c.post("/api/erasures", json={"cpf": "529.982.247-25"})
    assert response.status_code == 503
    assert "529" not in response.text
    assert vault.resolve("supervisor-client", token) == "529.982.247-25"  # retry is possible
