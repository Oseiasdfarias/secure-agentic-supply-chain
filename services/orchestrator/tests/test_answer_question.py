import pytest
from orchestrator_fakes import FakeChatAgent

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.use_cases import AnswerQuestion


def test_delegates_stripped_prompt():
    agent = FakeChatAgent("42 units")
    assert AnswerQuestion(agent)("  how many?  ") == "42 units"
    assert agent.prompts == ["how many?"]


@pytest.mark.parametrize("prompt", ["", "   ", "\n"])
def test_empty_prompt(prompt):
    with pytest.raises(InvalidPromptError, match="empty"):
        AnswerQuestion(FakeChatAgent())(prompt)


def test_prompt_too_long():
    with pytest.raises(InvalidPromptError, match="too long"):
        AnswerQuestion(FakeChatAgent(), max_chars=10)("x" * 11)
    assert AnswerQuestion(FakeChatAgent(), max_chars=10)("x" * 10) == "ok"


def test_agent_failure_is_wrapped_and_keeps_cause():
    cause = ConnectionError("gateway down")
    with pytest.raises(AgentUnavailableError) as exc:
        AnswerQuestion(FakeChatAgent(error=cause))("hi")
    assert exc.value.__cause__ is cause
