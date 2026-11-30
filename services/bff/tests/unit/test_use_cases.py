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


ACTORS = ("analyst-client", "supervisor-client")


def erase_setup():
    from supplychain.security.pii.model import PiiType
    from supplychain.security.pii.vaults import InMemoryVault

    vault = InMemoryVault()
    tokens = {a: vault.tokenize(a, PiiType.CPF, "529.982.247-25") for a in ACTORS}
    keep = vault.tokenize("analyst-client", PiiType.CPF, "111.444.777-35")
    return vault, tokens, keep


def test_supervisor_erases_a_cpf_for_every_actor():
    from supplychain.bff.application.use_cases import EraseSubject

    vault, tokens, keep = erase_setup()
    erasure = EraseSubject(FakeTokens(), FakeVerifier(), vault, ACTORS)(
        Sessions().start(Persona.SUPERVISOR), "529 982 247 25"
    )
    assert erasure.removed == 2
    assert len(erasure.receipt) >= 16
    assert all(vault.resolve(a, t) is None for a, t in tokens.items())
    assert vault.resolve("analyst-client", keep) == "111.444.777-35"


def test_analyst_cannot_erase_and_nothing_is_touched():
    from supplychain.bff.application.errors import ErasureForbiddenError
    from supplychain.bff.application.use_cases import EraseSubject

    vault, tokens, _ = erase_setup()
    with pytest.raises(ErasureForbiddenError):
        EraseSubject(FakeTokens(), FakeVerifier(), vault, ACTORS)(
            Sessions().start(Persona.ANALYST), "529.982.247-25"
        )
    assert all(vault.resolve(a, t) == "529.982.247-25" for a, t in tokens.items())


@pytest.mark.parametrize("bad", ["529.982.247-26", "111.111.111-11", "abc", "", "<CPF_1>"])
def test_erase_accepts_only_a_valid_cpf(bad):
    from supplychain.bff.application.errors import InvalidCpfError
    from supplychain.bff.application.use_cases import EraseSubject

    class Spy:
        calls = 0

        def erase(self, actor, kind, value):
            Spy.calls += 1

    with pytest.raises(InvalidCpfError):
        EraseSubject(FakeTokens(), FakeVerifier(), Spy(), ACTORS)(Sessions().start(Persona.SUPERVISOR), bad)
    assert Spy.calls == 0


def test_erasure_is_audited_with_a_receipt_and_without_the_cpf(caplog):
    from supplychain.bff.application.use_cases import EraseSubject

    caplog.set_level("INFO", logger="supplychain.audit")
    vault, _, _ = erase_setup()
    erasure = EraseSubject(FakeTokens(), FakeVerifier(), vault, ACTORS)(
        Sessions().start(Persona.SUPERVISOR), "529.982.247-25"
    )
    assert erasure.receipt in caplog.text
    assert "supervisor-client" in caplog.text
    for fragment in ("529", "982", "247", "52998224725"):
        assert fragment not in caplog.text


def test_erase_fails_closed_when_identity_is_down():
    from supplychain.bff.application.errors import IdentityUnavailableError
    from supplychain.bff.application.use_cases import EraseSubject

    class DownVerifier:
        def verify(self, token):
            raise ConnectionError("keycloak")

    vault, tokens, _ = erase_setup()
    with pytest.raises(IdentityUnavailableError):
        EraseSubject(FakeTokens(), DownVerifier(), vault, ACTORS)(
            Sessions().start(Persona.SUPERVISOR), "529.982.247-25"
        )
    assert all(vault.resolve(a, t) is not None for a, t in tokens.items())
