"""ADR 0026 in the browser's terms: saved conversations for operators, accounts for administrators, and
neither for the other."""

import pytest
from bff_fakes import (
    HOSTS,
    FakeApprovals,
    FakeDirectory,
    FakeIdentityProvider,
    FakeOrchestrator,
    FakeTokens,
    FakeVerifier,
    PeopleVerifier,
    sign_in,
    vault_with,
)
from fastapi.testclient import TestClient

from supplychain.bff.adapters.http_api import Features, People, Site, build_api
from supplychain.bff.application.approvals import DecideApproval, ListApprovals
from supplychain.bff.application.conversations import SavedConversations
from supplychain.bff.application.login import Login
from supplychain.bff.application.people import ManagePeople
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, Reveal

CHAT = "3f2b8c1e-0000-4000-8000-000000000001"


class Stack:
    def __init__(self, picker=False) -> None:
        self.orchestrator, self.directory = FakeOrchestrator(), FakeDirectory()
        tokens, sessions, gateway = FakeTokens(), Sessions(), FakeApprovals()
        login = Login(FakeIdentityProvider(), PeopleVerifier(), sessions)
        self.api = build_api(
            sessions,
            Chat(tokens, self.orchestrator),
            Reveal(tokens, FakeVerifier(), vault_with()[0]),
            Site("ollama", allowed_hosts=HOSTS, persona_picker=picker),
            Features(
                people=People(login, ListApprovals(login, gateway), DecideApproval(login, gateway)),
                conversations=SavedConversations(tokens, self.orchestrator),
                manage=ManagePeople(self.directory, sessions),
            ),
        )

    def browser(self, who=""):
        c = TestClient(self.api, follow_redirects=False)
        if who:
            assert sign_in(c, f"{who}-code").status_code == 303
        return c


@pytest.fixture
def stack():
    return Stack()


def test_a_question_goes_to_the_chosen_conversation_for_the_signed_in_person(stack):
    ana = stack.browser("ana")
    ana.post("/api/chat", json={"prompt": "oi", "conversation_id": CHAT})
    ana.post("/api/chat/stream", json={"prompt": "oi", "conversation_id": CHAT})
    assert [c[2] for c in stack.orchestrator.calls] == [CHAT, CHAT]
    assert stack.orchestrator.people == ["ana.analista", "ana.analista"]


@pytest.mark.parametrize("bad", ["../../../etc/passwd", "short", "x" * 65])
def test_a_malformed_conversation_id_is_refused(stack, bad):
    ana = stack.browser("ana")
    assert ana.post("/api/chat", json={"prompt": "oi", "conversation_id": bad}).status_code == 422
    assert stack.orchestrator.calls == []


def test_a_persona_picker_session_never_opens_a_saved_conversation():
    stack = Stack(picker=True)
    c = stack.browser()
    c.post("/api/sessions", json={"persona": "analyst"})
    c.post("/api/chat", json={"prompt": "oi", "conversation_id": CHAT})
    assert stack.orchestrator.calls[0][2] != CHAT
    assert c.get("/api/conversations").status_code == 403
    assert c.post("/api/sessions", json={"persona": "admin"}).status_code == 403


def test_list_read_rename_and_delete(stack):
    stack.orchestrator.saved = {"ana.analista": {CHAT: {"title": "Estoque", "messages": [{"role": "user"}]}}}
    ana, sergio = stack.browser("ana"), stack.browser("sergio")
    assert ana.get("/api/conversations").json() == {"conversations": [{"id": CHAT, "title": "Estoque"}]}
    assert ana.get(f"/api/conversations/{CHAT}").json() == {"messages": [{"role": "user"}]}
    assert sergio.get("/api/conversations").json() == {"conversations": []}
    assert sergio.get(f"/api/conversations/{CHAT}").status_code == 404
    assert sergio.delete(f"/api/conversations/{CHAT}").status_code == 404
    assert ana.post(f"/api/conversations/{CHAT}", json={"title": "Novo"}).json() == {"title": "Novo"}
    assert ana.post(f"/api/conversations/{CHAT}", json={"title": "  "}).status_code == 422
    assert ana.delete(f"/api/conversations/{CHAT}").json() == {"deleted": True}
    assert ana.get(f"/api/conversations/{CHAT}").status_code == 404


def test_conversations_say_when_the_orchestrator_is_down(stack):
    ana = stack.browser("ana")
    stack.orchestrator.error = ConnectionError("10.0.0.5")
    response = ana.get("/api/conversations")
    assert response.status_code == 503
    assert "10.0" not in response.text


def test_a_cross_origin_delete_is_refused(stack):
    ana = stack.browser("ana")
    evil = {"Origin": "https://evil.example"}
    assert ana.delete(f"/api/conversations/{CHAT}", headers=evil).status_code == 403


def test_an_administrator_has_no_agent_no_data_and_no_approvals(stack):
    """alice also holds the supervisor role: the admin role wins, so the duties never meet in one session."""
    alice = stack.browser("alice")
    assert alice.get("/api/me").json() == {"username": "alice.admin", "persona": "admin"}
    for method, path, body in (
        ("POST", "/api/chat", {"prompt": "oi"}),
        ("POST", "/api/chat/stream", {"prompt": "oi"}),
        ("POST", "/api/reveal", {"token": "<CPF_1>"}),
        ("GET", "/api/conversations", None),
        ("GET", "/api/approvals", None),
        ("POST", "/api/approvals/a1", {"decision": "approve"}),
    ):
        assert alice.request(method, path, json=body).status_code == 403, path
    assert stack.orchestrator.calls == []


@pytest.mark.parametrize("who", ["ana", "sergio"])
def test_operators_cannot_manage_accounts(stack, who):
    c = stack.browser(who)
    new = {"username": "novo.um", "first_name": "Novo", "last_name": "Um", "role": "admin"}
    assert c.get("/api/people").status_code == 403
    assert c.post("/api/people", json=new).status_code == 403
    assert c.post("/api/people/2", json={"role": "admin"}).status_code == 403
    assert c.post("/api/people/2/password").status_code == 403
    assert stack.browser().get("/api/people").status_code == 401
    assert len(stack.directory.accounts) == 3


def test_create_answers_the_temporary_password_once(stack, caplog):
    caplog.set_level("INFO", logger="supplychain.audit")
    alice = stack.browser("alice")
    new = {"username": "Bia.Souza", "first_name": "Bia", "last_name": "Souza D'Ávila", "role": "analyst"}
    response = alice.post("/api/people", json=new)
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["person"]["username"] == "bia.souza"
    password = body["temporary_password"]
    assert len(password) >= 16
    assert password not in alice.get("/api/people").text + caplog.text
    assert "bia.souza created as analyst by alice.admin" in caplog.text
    assert alice.post("/api/people", json=new).status_code == 409


@pytest.mark.parametrize(
    "field",
    [{"username": "a b"}, {"username": "1x"}, {"first_name": "<b>"}, {"last_name": ""}, {"role": "root"}],
)
def test_invalid_details_are_refused(stack, field):
    alice = stack.browser("alice")
    new = {"username": "bia.souza", "first_name": "Bia", "last_name": "Souza", "role": "analyst"}
    assert alice.post("/api/people", json=new | field).status_code == 422
    assert len(stack.directory.accounts) == 3


@pytest.mark.parametrize(
    ("path", "body"), [("", {"enabled": False}), ("", {"role": "supervisor"}), ("/password", None)]
)
def test_taking_access_away_ends_the_open_sessions(stack, path, body):
    alice, ana, sergio = stack.browser("alice"), stack.browser("ana"), stack.browser("sergio")
    assert alice.post(f"/api/people/2{path}", json=body).status_code == 200
    assert ana.get("/api/me").status_code == 401
    assert sergio.get("/api/me").status_code == 200
    assert stack.directory.signed_out == ["2"]


def test_an_administrator_cannot_change_their_own_account(stack):
    alice = stack.browser("alice")
    assert alice.post("/api/people/3", json={"enabled": False}).status_code == 409
    assert alice.post("/api/people/3/password").status_code == 409
    assert stack.directory.accounts["3"].enabled
    assert alice.post("/api/people/99", json={"enabled": False}).status_code == 404


def test_a_username_that_could_name_another_memory_cannot_sign_in(stack):
    assert sign_in(stack.browser(), "odd-code").status_code == 400


def test_the_orchestrator_is_told_who_is_asking_and_only_for_that_client():
    import httpx

    from supplychain.bff.adapters.orchestrator_client import HttpOrchestrator
    from supplychain.bff.application.ports import Asker
    from supplychain.security.auth.model import Credentials
    from supplychain.security.auth.person import PERSON_HEADER, PersonAssertions

    seen: list[httpx.Request] = []

    def answer(request):
        seen.append(request)
        return httpx.Response(200, json={"conversations": []})

    people = PersonAssertions("k" * 43)
    http = httpx.Client(base_url="http://orch", transport=httpx.MockTransport(answer))
    orchestrator = HttpOrchestrator(http, people)
    orchestrator.conversations(Asker(Credentials("t"), "analyst-client", "ana.analista"), {"op": "list"})
    orchestrator.ask("oi", Asker(Credentials("t"), "analyst-client"), "s1")
    assert people.verify(seen[0].headers[PERSON_HEADER], "analyst-client") == "ana.analista"
    assert PERSON_HEADER not in seen[1].headers  # nobody signed in: nobody is named
