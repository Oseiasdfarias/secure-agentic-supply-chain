import pytest
from orchestrator_fakes import ANALYST, ANALYST_CREDS, PRINCIPALS, FakeChatAgent

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.errors import ForbiddenError


def test_delegates_stripped_prompt():
    agent = FakeChatAgent("42 units")
    assert AnswerQuestion(agent)("  how many?  ", ANALYST, ANALYST_CREDS) == "42 units"
    assert agent.prompts == ["how many?"]


@pytest.mark.parametrize("prompt", ["", "   ", "\n"])
def test_empty_prompt(prompt):
    with pytest.raises(InvalidPromptError, match="empty"):
        AnswerQuestion(FakeChatAgent())(prompt, ANALYST, ANALYST_CREDS)


def test_prompt_too_long():
    with pytest.raises(InvalidPromptError, match="too long"):
        AnswerQuestion(FakeChatAgent(), max_chars=10)("x" * 11, ANALYST, ANALYST_CREDS)
    assert AnswerQuestion(FakeChatAgent(), max_chars=10)("x" * 10, ANALYST, ANALYST_CREDS) == "ok"


def test_agent_failure_is_wrapped_and_keeps_cause():
    cause = ConnectionError("gateway down")
    with pytest.raises(AgentUnavailableError) as exc:
        AnswerQuestion(FakeChatAgent(error=cause))("hi", ANALYST, ANALYST_CREDS)
    assert exc.value.__cause__ is cause


def test_caller_without_read_scope_is_forbidden():
    agent = FakeChatAgent()
    with pytest.raises(ForbiddenError):
        AnswerQuestion(agent)("hi", PRINCIPALS["no-scope-token"], ANALYST_CREDS)
    assert agent.prompts == []


def test_credentials_reach_the_agent():
    agent = FakeChatAgent()
    AnswerQuestion(agent)("hi", ANALYST, ANALYST_CREDS)
    assert agent.credentials == [ANALYST_CREDS]
