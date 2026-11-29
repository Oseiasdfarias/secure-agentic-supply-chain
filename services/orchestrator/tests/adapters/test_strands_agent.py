import pytest
from orchestrator_fakes import pseudonymizer
from strands.models.ollama import OllamaModel

from supplychain.orchestrator.adapters.strands_agent import SYSTEM_PROMPT, StrandsChatAgent
from supplychain.orchestrator.application.errors import AgentUnavailableError
from supplychain.orchestrator.application.use_cases import AnswerQuestion
from supplychain.security.auth.model import READ, Credentials, Principal


def test_unreachable_gateway_becomes_agent_unavailable():
    agent = StrandsChatAgent(
        OllamaModel("http://127.0.0.1:1", model_id="none"), "http://127.0.0.1:1/mcp", startup_timeout=2
    )
    with pytest.raises(AgentUnavailableError):
        AnswerQuestion(agent, pseudonymizer())(
            "hello", Principal("analyst-client", frozenset({READ})), Credentials("t")
        )


def test_system_prompt_guides_tool_use():
    for prefix in ("inventory___", "suppliers___", "orders___", "quality___"):
        assert prefix in SYSTEM_PROMPT
    assert "never invent" in SYSTEM_PROMPT.lower()
