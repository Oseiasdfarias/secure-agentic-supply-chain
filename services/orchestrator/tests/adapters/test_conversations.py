"""Saved conversations over the real SQLite store and the AgentCore HTTP contract: each person sees only their
own, pseudonymized, and an erasure or an emptied vault reaches them."""

from datetime import UTC, datetime, timedelta

import pytest
from orchestrator_fakes import FakeChatAgent, FakeScheduler, FakeTokenVerifier, guardrails, pseudonymizer
from starlette.testclient import TestClient

from supplychain.orchestrator.adapters.agentcore_app import build_app
from supplychain.orchestrator.adapters.sqlite_memory import SqliteMemoryStore
from supplychain.orchestrator.application.conversations import Conversations
from supplychain.orchestrator.application.memory import (
    ConversationMemory,
    MemoryRecord,
    PurgeMemory,
    Strategy,
    namespace,
)
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.person import PERSON_HEADER, PersonAssertions

CPF = "529.982.247-25"
PEOPLE = PersonAssertions("k" * 43)
SESSION = "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id"


class Panel:
    """The orchestrator as the BFF sees it, with a vault that can be emptied and a clock that can move."""

    def __init__(self, tmp_path) -> None:
        self.now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        self.epoch = "epoch-1"
        self.agent = FakeChatAgent("ok")
        pseudo = pseudonymizer()
        self.store = SqliteMemoryStore(
            tmp_path / "m.sqlite3", "mem", timedelta(days=30), clock=lambda: self.now
        )
        memory = ConversationMemory(self.store, FakeScheduler(), vault_epoch=lambda: self.epoch)
        use_case = AnswerQuestion(self.agent, pseudo, guardrails(), memory=memory)
        conversations = Conversations(self.store, pseudo, lambda: self.epoch)
        app = build_app(use_case, FakeTokenVerifier(), PurgeMemory(self.store), conversations, PEOPLE)
        self.http = TestClient(app)

    def send(self, payload, person="ana", role="analyst", session=None, assertion=None):
        headers = {"Authorization": f"Bearer {role}-token"}
        if assertion or person:
            headers[PERSON_HEADER] = assertion or PEOPLE.issue(person, f"{role}-client")
        if session:
            headers[SESSION] = session
        return self.http.post("/invocations", json=payload, headers=headers).json()

    def ask(self, prompt, session="c1", **who):
        return self.send({"prompt": prompt}, session=session, **who)

    def do(self, op, conversation=None, title=None, **who):
        return self.send({"conversations": {"op": op, "id": conversation, "title": title}}, **who)


@pytest.fixture
def panel(tmp_path):
    return Panel(tmp_path)


def titles(body):
    return [(c["id"], c["title"]) for c in body["conversations"]]


def test_a_conversation_is_listed_by_its_first_question_and_read_back_with_its_trace(panel):
    panel.ask(f"Pedidos do CPF {CPF}?")
    panel.now += timedelta(minutes=5)
    panel.ask("e o estoque?")
    listed = panel.do("list")
    assert titles(listed) == [("c1", "Pedidos do CPF <CPF_1>?")]
    assert listed["conversations"][0]["updated_at"] == panel.now.isoformat()
    messages = panel.do("read", "c1")["messages"]
    assert [(m["role"], m["text"]) for m in messages] == [
        ("user", "Pedidos do CPF <CPF_1>?"),
        ("assistant", "ok"),
        ("user", "e o estoque?"),
        ("assistant", "ok"),
    ]
    assert {"layer": "pii", "action": "pseudonymized", "detail": "CPF x1"} in messages[1]["trace"]
    assert messages[0]["trace"] == []
    assert CPF not in str(listed) + str(messages)


def test_the_latest_conversation_comes_first(panel):
    panel.ask("primeira", session="c1")
    panel.ask("segunda", session="c2")
    panel.ask("de novo", session="c1")
    assert [c for c, _ in titles(panel.do("list"))] == ["c1", "c2"]


def test_two_people_of_the_same_role_share_nothing(panel):
    panel.ask("segredo da ana", session="c1", person="ana")
    panel.ask("pergunta do beto", session="c1", person="beto")  # even with the same conversation id
    assert panel.agent.contexts[1].history == ()
    assert titles(panel.do("list", person="beto")) == [("c1", "pergunta do beto")]
    panel.ask("outra da ana", session="so-da-ana", person="ana")
    for op, title in (("read", None), ("rename", "meu"), ("delete", None)):
        body = panel.do(op, "so-da-ana", title, person="beto")
        assert body == {"error": "conversation not found"}
    assert len(panel.do("read", "so-da-ana", person="ana")["messages"]) == 2


def test_without_a_verified_person_there_are_no_conversations(panel):
    panel.ask("oi", person=None)
    assert panel.do("list", person=None) == {"error": "forbidden"}


@pytest.mark.parametrize("assertion", ["junk", PEOPLE.issue("ana", "supervisor-client")])
def test_a_bad_statement_is_refused_not_ignored(panel, assertion):
    assert panel.ask("oi", assertion=assertion) == {"error": "forbidden"}
    assert panel.agent.prompts == []


def test_rename_is_pseudonymized_and_validated(panel):
    panel.ask("oi")
    assert panel.do("rename", "c1", f"  Cliente   {CPF} ") == {"title": "Cliente <CPF_1>"}
    assert titles(panel.do("list")) == [("c1", "Cliente <CPF_1>")]
    for bad in ("   ", "x" * 81):
        assert "error" in panel.do("rename", "c1", bad)
    assert "error" in panel.do("rename", "../x", "t")


def test_delete_forgets_the_turns_and_the_summary(panel):
    panel.ask("oi")
    ns = namespace(Strategy.SUMMARY, "analyst-client@ana", "c1")
    panel.store.save_records([MemoryRecord(ns, Strategy.SUMMARY, "Resumo", panel.now)])
    assert panel.do("delete", "c1") == {"deleted": True}
    assert panel.do("list") == {"conversations": []}
    assert panel.store.retrieve_records(ns, "Resumo", 5) == []
    panel.ask("volta", session="c1")
    assert panel.agent.contexts[-1].history == ()


def test_conversations_expire_with_the_memory(panel):
    panel.ask("oi")
    panel.now += timedelta(days=31)
    assert panel.do("list") == {"conversations": []}
    assert panel.do("read", "c1") == {"error": "conversation not found"}


def test_an_erasure_reaches_every_person_of_the_role_and_no_one_else(panel):
    panel.ask(f"CPF {CPF}", person="ana")
    panel.ask(f"CPF {CPF}", person="beto")
    panel.ask("sem dados", session="c2", person="beto")
    panel.do("rename", "c2", f"sobre {CPF}", person="beto")
    panel.ask(f"CPF {CPF}", person="sergio", role="supervisor")
    purge = {"purge": {"actor": "analyst-client", "token": "<CPF_1>"}}
    assert panel.send(purge, person=None, role="supervisor") == {"purged": 2}
    everything = [panel.do("read", "c1", person=p).get("messages", []) for p in ("ana", "beto")]
    assert "<CPF_1>" not in str(everything)
    assert titles(panel.do("list", person="beto"))[0] == ("c2", "sem dados")
    assert "<CPF_1>" in str(panel.do("read", "c1", person="sergio", role="supervisor"))


def test_an_emptied_vault_unlinks_old_pseudonyms(panel):
    """The local vault has no persistence: after a restart <CPF_1> is handed out again, to someone else."""
    panel.ask(f"CPF {CPF}")
    ns = namespace(Strategy.SEMANTIC, "analyst-client@ana", "c1")
    facts = [("fala de <CPF_1>", Strategy.SEMANTIC), ("gosta de tabelas", Strategy.SEMANTIC)]
    panel.store.save_records([MemoryRecord(ns, s, text, panel.now) for text, s in facts])
    panel.epoch = "epoch-2"
    assert panel.do("read", "c1")["messages"][0]["text"] == "CPF [CPF]"
    assert titles(panel.do("list")) == [("c1", "CPF [CPF]")]
    panel.ask("continua")
    context = panel.agent.contexts[-1]
    assert context.history[0].text == "CPF [CPF]"
    assert context.notes == ("gosta de tabelas",)
    panel.ask(f"agora o {CPF}", session="c2")  # tokens of the new vault stay
    assert "<CPF_1>" in panel.do("read", "c2")["messages"][0]["text"]


@pytest.mark.parametrize(
    "request_", ["x", {}, {"op": "drop", "id": "c1"}, {"op": "read"}, {"op": "rename", "id": "c1"}]
)
def test_malformed_requests_get_a_safe_error(panel, request_):
    assert "error" in panel.send({"conversations": request_})
