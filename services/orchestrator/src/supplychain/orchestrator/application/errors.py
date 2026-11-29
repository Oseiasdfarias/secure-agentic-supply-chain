"""Errors returned to the caller of the orchestrator. Messages never contain the prompt."""


class OrchestratorError(Exception):
    """Base class: the message is safe to return to the caller."""


class InvalidPromptError(OrchestratorError):
    pass


class AgentUnavailableError(OrchestratorError):
    pass
