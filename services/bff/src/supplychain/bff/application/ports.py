"""Ports of the BFF: tokens for a persona, and the orchestrator's AgentCore API."""

from __future__ import annotations

from typing import Any, Protocol

from supplychain.bff.application.model import Persona
from supplychain.security.auth.model import Credentials


class TokenProvider(Protocol):
    def credentials(self, persona: Persona) -> Credentials:
        """A valid access token for the persona (OAuth2 client credentials, cached until it expires)."""
        ...


class Orchestrator(Protocol):
    def ask(self, prompt: str, credentials: Credentials, session_id: str) -> dict[str, Any]:
        """POST /invocations: ``{"result": …, "trace": […]}`` or ``{"error": …}``."""
        ...

    def purge_memory(self, credentials: Credentials, actor: str, token: str, session_id: str) -> int:
        """POST /invocations ``{"purge": …}``: the actor's memory forgets ``token``; how many items went."""
        ...
