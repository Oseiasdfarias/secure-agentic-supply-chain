import pytest
from orchestrator_fakes import ANALYST, ANALYST_CREDS, PRINCIPALS, DownVault, FakeChatAgent, pseudonymizer

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.pii.errors import SecurityLayerUnavailableError

CPF = "529.982.247-25"


def answer(agent: FakeChatAgent, max_chars: int = 4000) -> AnswerQuestion:
    return AnswerQuestion(agent, pseudonymizer(), max_chars=max_chars)


def test_delegates_stripped_prompt():
    agent = FakeChatAgent("42 units")
    assert answer(agent)("  how many?  ", ANALYST, ANALYST_CREDS).text == "42 units"
    assert agent.prompts == ["how many?"]


@pytest.mark.parametrize("prompt", ["", "   ", "\n"])
def test_empty_prompt(prompt):
    with pytest.raises(InvalidPromptError, match="empty"):
        answer(FakeChatAgent())(prompt, ANALYST, ANALYST_CREDS)


def test_prompt_too_long():
    with pytest.raises(InvalidPromptError, match="too long"):
        answer(FakeChatAgent(), max_chars=10)("x" * 11, ANALYST, ANALYST_CREDS)
    assert answer(FakeChatAgent(), max_chars=10)("x" * 10, ANALYST, ANALYST_CREDS).text == "ok"


def test_agent_failure_is_wrapped_and_keeps_cause():
    cause = ConnectionError("gateway down")
    with pytest.raises(AgentUnavailableError) as exc:
        answer(FakeChatAgent(error=cause))("hi", ANALYST, ANALYST_CREDS)
    assert exc.value.__cause__ is cause


def test_caller_without_read_scope_is_forbidden():
    agent = FakeChatAgent()
    with pytest.raises(ForbiddenError):
        answer(agent)("hi", PRINCIPALS["no-scope-token"], ANALYST_CREDS)
    assert agent.prompts == []


def test_credentials_reach_the_agent():
    agent = FakeChatAgent()
    answer(agent)("hi", ANALYST, ANALYST_CREDS)
    assert agent.credentials == [ANALYST_CREDS]


def test_personal_data_in_the_prompt_never_reaches_the_agent():
    """ADR 0004 gap 2: what the user types is pseudonymized before the LLM sees it."""
    agent = FakeChatAgent()
    result = answer(agent)(
        f"Pedidos de Júlia Vieira, CPF {CPF}, tel (51) 99876-5432?", ANALYST, ANALYST_CREDS
    )
    sent = agent.prompts[0]
    assert sent == "Pedidos de <PERSON_1>, CPF <CPF_1>, tel <PHONE_1>?"
    for raw in ("Júlia", CPF, "99876"):
        assert raw not in sent
    assert result.pii == {"PERSON": 1, "CPF": 1, "PHONE": 1}


def test_tokens_are_scoped_to_the_caller():
    agent = FakeChatAgent()
    shared = pseudonymizer()
    use_case = AnswerQuestion(agent, shared)
    use_case(f"CPF {CPF}", ANALYST, ANALYST_CREDS)
    assert shared.resolve_text("<CPF_1>", ANALYST.client_id) == CPF
    assert shared.resolve_text("<CPF_1>", "supervisor-client") == "<CPF_1>"


def test_vault_down_fails_closed():
    agent = FakeChatAgent()
    with pytest.raises(SecurityLayerUnavailableError):
        AnswerQuestion(agent, pseudonymizer(DownVault()))(f"CPF {CPF}", ANALYST, ANALYST_CREDS)
    assert agent.prompts == []  # nothing was sent on with raw text
