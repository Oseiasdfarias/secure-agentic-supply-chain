"""Ports of the BFF: tokens for a persona, and the orchestrator's AgentCore API."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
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

    def ask_stream(self, prompt: str, credentials: Credentials, session_id: str) -> Iterator[dict[str, Any]]:
        """POST /invocations with ``"stream": true``: typed progress events, then a ``final`` (P07)."""
        ...

    def purge_memory(self, credentials: Credentials, actor: str, token: str, session_id: str) -> int:
        """POST /invocations ``{"purge": …}``: the actor's memory forgets ``token``; how many items went."""
        ...


@dataclass(frozen=True, slots=True)
class LoginTokens:
    """A person's tokens from the authorization-code flow. Kept in the BFF only; never sent to the browser."""

    access: Credentials
    refresh: str = field(repr=False)
    expires_in: float  # seconds


class IdentityProvider(Protocol):
    """OIDC authorization code + PKCE (Keycloak locally, Cognito hosted UI on AWS)."""

    def authorize_url(self, state: str, challenge: str, approve: bool = False) -> str:
        """Where to send the browser. ``approve``: a supervisor's silent second hop for the approve scope."""
        ...

    def exchange(self, code: str, verifier: str) -> LoginTokens: ...
    def refresh(self, refresh_token: str) -> LoginTokens: ...
    def logout_url(self) -> str: ...


class Approvals(Protocol):
    """The gateway's approval routes, called with the signed-in person's own token."""

    def pending(self, credentials: Credentials) -> list[dict[str, Any]]: ...
    def decide(self, credentials: Credentials, approval_id: str, decision: str) -> dict[str, Any]: ...
