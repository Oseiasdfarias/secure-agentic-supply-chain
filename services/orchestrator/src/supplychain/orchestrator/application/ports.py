"""Ports of the orchestrator. ChatAgent implementations: Strands (real) and fakes (tests)."""

from typing import Protocol

from supplychain.security.auth.model import Credentials


class ChatAgent(Protocol):
    def answer(self, prompt: str, credentials: Credentials) -> str:
        """Answer a user question, calling tools on behalf of the caller (``credentials`` are forwarded)."""
        ...
