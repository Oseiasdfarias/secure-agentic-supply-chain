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
    erasure = EraseSubject(FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(), ACTORS)(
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
        EraseSubject(FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(), ACTORS)(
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
        EraseSubject(FakeTokens(), FakeVerifier(), Spy(), FakeOrchestrator(), ACTORS)(
            Sessions().start(Persona.SUPERVISOR), bad
        )
    assert Spy.calls == 0


def test_erasure_is_audited_with_a_receipt_and_without_the_cpf(caplog):
    from supplychain.bff.application.use_cases import EraseSubject

    caplog.set_level("INFO", logger="supplychain.audit")
    vault, _, _ = erase_setup()
    erasure = EraseSubject(FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(), ACTORS)(
        Sessions().start(Persona.SUPERVISOR), "529.982.247-25"
    )
    assert erasure.receipt in caplog.text
    assert "supervisor-client" in caplog.text
    logged = caplog.text.replace(erasure.receipt, "")  # a random hex receipt can contain "529" by chance
    for fragment in ("529", "982", "247", "52998224725"):
        assert fragment not in logged


def test_erase_fails_closed_when_identity_is_down():
    from supplychain.bff.application.errors import IdentityUnavailableError
    from supplychain.bff.application.use_cases import EraseSubject

    class DownVerifier:
        def verify(self, token):
            raise ConnectionError("keycloak")

    vault, tokens, _ = erase_setup()
    with pytest.raises(IdentityUnavailableError):
        EraseSubject(FakeTokens(), DownVerifier(), vault, FakeOrchestrator(), ACTORS)(
            Sessions().start(Persona.SUPERVISOR), "529.982.247-25"
        )
    assert all(vault.resolve(a, t) is not None for a, t in tokens.items())


# --- the audit trail after an erasure must not link events back to the person --------------------------
# (raised by a reader on LinkedIn: "can a request ID in a trace still link an event to the customer?")


def _audit_after_erasure_and_reveal(caplog):
    """Erase a CPF, then try to reveal one of its now-orphaned tokens, and return the session and the log."""
    from supplychain.bff.application.use_cases import EraseSubject

    caplog.set_level("INFO", logger="supplychain.audit")
    vault, tokens, _ = erase_setup()
    session = Sessions().start(Persona.SUPERVISOR)
    EraseSubject(FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(), ACTORS)(session, "529.982.247-25")
    with pytest.raises(NotFoundError):
        Reveal(FakeTokens(), FakeVerifier(), vault)(session, tokens["supervisor-client"])
    return session, tokens, caplog.text


def test_audit_never_carries_a_session_id_or_a_token_number(caplog):
    session, tokens, audit_text = _audit_after_erasure_and_reveal(caplog)
    assert "erasure" in audit_text
    assert "reveal miss" in audit_text  # the failed reveal is audited too
    assert session.id not in audit_text  # the browser cookie
    assert session.agent_session_id not in audit_text  # the id the agent runtime logs
    for token in tokens.values():
        assert (
            token.strip("<>") not in audit_text
        )  # no <CPF_1> either: it would be a handle for "that person"


def test_two_erasures_of_the_same_cpf_leave_unrelated_receipts():
    from supplychain.bff.application.use_cases import EraseSubject

    vault, _, _ = erase_setup()
    erase = EraseSubject(FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(), ACTORS)
    session = Sessions().start(Persona.SUPERVISOR)
    first, second = erase(session, "529.982.247-25"), erase(session, "529.982.247-25")
    assert first.receipt != second.receipt  # random: not a hash of the CPF, so it can't be recomputed
    assert second.removed == 0  # idempotent; the second call finds nothing


def test_the_vaults_lookup_key_never_reaches_the_audit(caplog):
    _, _, audit_text = _audit_after_erasure_and_reveal(caplog)
    assert "hmac" not in audit_text.lower()
    assert not any(
        len(w) >= 32 and set(w) <= set("0123456789abcdef") for w in audit_text.split()
    )  # no digest


def test_memory_is_purged_before_the_mapping_and_with_the_supervisors_token():
    from supplychain.bff.application.use_cases import EraseSubject

    vault, tokens, _ = erase_setup()
    orchestrator, order = FakeOrchestrator(), []

    class Watching:
        def lookup(self, *a):
            return vault.lookup(*a)

        def erase(self, *a):
            order.append(("erase", len(orchestrator.purges)))
            return vault.erase(*a)

    EraseSubject(FakeTokens(), FakeVerifier(), Watching(), orchestrator, ACTORS)(
        Sessions().start(Persona.SUPERVISOR), "529.982.247-25"
    )
    assert sorted(orchestrator.purges) == sorted(("supervisor-token", a, t) for a, t in tokens.items())
    assert order == [("erase", 1), ("erase", 2)]  # each mapping is deleted only after its memory was purged


def test_a_failed_memory_purge_leaves_the_vault_intact_so_a_retry_works(caplog):
    from supplychain.bff.application.use_cases import EraseSubject

    caplog.set_level("INFO", logger="supplychain.audit")
    vault, tokens, _ = erase_setup()
    session = Sessions().start(Persona.SUPERVISOR)
    with pytest.raises(AgentUnavailableError):
        EraseSubject(
            FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(purge_error=OSError("down")), ACTORS
        )(session, "529.982.247-25")
    assert all(vault.resolve(a, t) == "529.982.247-25" for a, t in tokens.items())  # nothing was erased
    assert "memory purge failed" in caplog.text
    retry = EraseSubject(FakeTokens(), FakeVerifier(), vault, FakeOrchestrator(), ACTORS)(
        session, "529.982.247-25"
    )
    assert retry.removed == 2
    assert all(vault.resolve(a, t) is None for a, t in tokens.items())


def test_an_actor_without_a_token_for_the_cpf_costs_no_purge_call():
    from supplychain.bff.application.use_cases import EraseSubject

    vault, _, _ = erase_setup()
    orchestrator = FakeOrchestrator()
    EraseSubject(FakeTokens(), FakeVerifier(), vault, orchestrator, ("nobody-client",))(
        Sessions().start(Persona.SUPERVISOR), "529.982.247-25"
    )
    assert orchestrator.purges == []


def test_a_reveal_is_audited_under_the_persons_name(caplog):
    caplog.set_level("INFO", logger="supplychain.audit")
    vault, token = vault_with()
    session = Sessions().start(Persona.SUPERVISOR, "sergio.supervisor")
    Reveal(FakeTokens(), FakeVerifier(), vault)(session, token)
    assert "reveal by supervisor-client (sergio.supervisor) of a PERSON pseudonym" in caplog.text
