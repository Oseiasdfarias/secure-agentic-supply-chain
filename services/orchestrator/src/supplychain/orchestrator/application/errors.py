"""Errors returned to the caller of the orchestrator. Messages never contain the prompt."""


class OrchestratorError(Exception):
    """Base class: the message is safe to return to the caller."""


class InvalidPromptError(OrchestratorError):
    pass


class AgentUnavailableError(OrchestratorError):
    pass


class BudgetExceededError(OrchestratorError):
    """The agent loop crossed its per-request budget; ``reason`` is tool_calls, tokens or time."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"request budget exceeded: {reason}")
        self.reason = reason
