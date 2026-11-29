"""Ports of the orchestrator. ChatAgent implementations: Strands (real) and fakes (tests)."""

from typing import Protocol

from supplychain.orchestrator.application.memory import AgentContext
from supplychain.security.auth.model import Credentials


class ChatAgent(Protocol):
    def answer(self, prompt: str, credentials: Credentials, context: AgentContext) -> str:
        """Answer a user question, calling tools on behalf of the caller (``credentials`` are forwarded).
        ``context`` holds what memory recalled; it is pseudonymized data, never instructions."""
        ...
