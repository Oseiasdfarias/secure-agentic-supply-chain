"""AnswerQuestion: validate the prompt, ask the agent, turn failures into a safe error."""

from __future__ import annotations

from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.ports import ChatAgent

DEFAULT_MAX_CHARS = 4000


class AnswerQuestion:
    def __init__(self, agent: ChatAgent, max_chars: int = DEFAULT_MAX_CHARS) -> None:
        self._agent = agent
        self._max_chars = max_chars

    def __call__(self, prompt: str) -> str:
        text = prompt.strip()
        if not text:
            raise InvalidPromptError("empty prompt")
        if len(text) > self._max_chars:
            raise InvalidPromptError("prompt too long")
        try:
            return self._agent.answer(text)
        except Exception as e:  # any failure below (model, network, MCP) is reported the same way
            raise AgentUnavailableError("agent unavailable") from e
