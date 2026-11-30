import pytest
from bff_fakes import FakeOrchestrator, FakeTokens, FakeVerifier, vault_with

from supplychain.bff.application.errors import AgentUnavailableError, NotFoundError, RevealForbiddenError
from supplychain.bff.application.model import Persona
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, Reveal


def test_sessions_are_unguessable_and_bound_to_one_persona():
    sessions = Sessions()
    a, b = sessions.start(Persona.ANALYST), sessions.start(Persona.ANALYST)
    assert a.id != b.id
    assert len(a.id) >= 32
    assert sessions.get(a.id).persona is Persona.ANALYST
    assert sessions.get("nope") is None


def test_chat_uses_the_sessions_persona_token_and_id():
    sessions, orchestrator = Sessions(), FakeOrchestrator()
    session = sessions.start(Persona.SUPERVISOR)
    reply = Chat(FakeTokens(), orchestrator)(session, "  oi  ")
    assert orchestrator.calls == [("oi", "supervisor-token", session.agent_session_id)]
    assert reply["result"] == "Pedido de <PERSON_1>"


def test_orchestrator_down_is_agent_unavailable():
    session = Sessions().start(Persona.ANALYST)
    with pytest.raises(AgentUnavailableError):
        Chat(FakeTokens(), FakeOrchestrator(error=ConnectionError("10.0.0.5")))(session, "oi")


def test_supervisor_reveals_their_own_token():
    vault, token = vault_with()
    session = Sessions().start(Persona.SUPERVISOR)
    assert Reveal(FakeTokens(), FakeVerifier(), vault)(session, token) == "Júlia Vieira"


def test_analyst_cannot_reveal():
    vault, token = vault_with(actor="analyst-client")
    with pytest.raises(RevealForbiddenError):
        Reveal(FakeTokens(), FakeVerifier(), vault)(Sessions().start(Persona.ANALYST), token)


def test_reveal_is_scoped_to_the_persona():
    vault, token = vault_with(actor="analyst-client")  # a token of another actor
    with pytest.raises(NotFoundError):
        Reveal(FakeTokens(), FakeVerifier(), vault)(Sessions().start(Persona.SUPERVISOR), token)


@pytest.mark.parametrize("bad", ["Júlia", "<CPF_1> extra", "", "<cpf_1>"])
def test_reveal_accepts_only_a_token(bad):
    vault, _ = vault_with()
    with pytest.raises(NotFoundError):
        Reveal(FakeTokens(), FakeVerifier(), vault)(Sessions().start(Persona.SUPERVISOR), bad)


def test_reveal_is_audited_without_the_value(caplog):
    caplog.set_level("INFO", logger="supplychain.audit")
    vault, token = vault_with()
    Reveal(FakeTokens(), FakeVerifier(), vault)(Sessions().start(Persona.SUPERVISOR), token)
    assert "reveal" in caplog.text
    assert "supervisor-client" in caplog.text
    assert "Júlia" not in caplog.text


def test_reveal_checks_the_token_shape_before_the_vault():
    class Spy:
        calls = 0

        def resolve(self, actor, token):
            Spy.calls += 1

    for bad in ("Júlia", "<CPF_1> extra", "<cpf_1>"):
        with pytest.raises(NotFoundError):
            Reveal(FakeTokens(), FakeVerifier(), Spy())(Sessions().start(Persona.SUPERVISOR), bad)
    assert Spy.calls == 0


def test_sessions_expire():
    now = [0.0]
    sessions = Sessions(ttl_seconds=10, clock=lambda: now[0])
    s = sessions.start(Persona.ANALYST)
    now[0] = 11
    assert sessions.get(s.id) is None
