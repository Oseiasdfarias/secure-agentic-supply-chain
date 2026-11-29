"""Ports of the orchestrator. ChatAgent implementations: Strands (real) and fakes (tests)."""

from typing import Protocol


class ChatAgent(Protocol):
    def answer(self, prompt: str) -> str:
        """Answer a user question, using tools as needed."""
        ...
