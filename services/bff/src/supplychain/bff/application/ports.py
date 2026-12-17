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


@dataclass(frozen=True, slots=True)
class Asker:
    """Who a request to the agent is for: the persona's machine token, and the person when one signed in."""

    credentials: Credentials
    client_id: str
    person: str = ""


class Orchestrator(Protocol):
    def ask(self, prompt: str, asker: Asker, session_id: str) -> dict[str, Any]:
        """POST /invocations: ``{"result": …, "trace": […]}`` or ``{"error": …}``."""
        ...

    def ask_stream(self, prompt: str, asker: Asker, session_id: str) -> Iterator[dict[str, Any]]:
        """POST /invocations with ``"stream": true``: typed progress events, then a ``final`` (P07)."""
        ...

    def conversations(self, asker: Asker, request: dict[str, str]) -> dict[str, Any]:
        """POST /invocations ``{"conversations": …}``: the person's saved chats, or ``{"error": …}``."""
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


@dataclass(frozen=True, slots=True)
class Person:
    """An operator account, as the identity provider keeps it."""

    id: str
    username: str
    first_name: str
    last_name: str
    role: str  # a Persona value; "" for an account with none (it cannot sign in)
    enabled: bool
    created_at: str  # ISO 8601


class Directory(Protocol):
    """The identity provider's user administration. Passwords go in, and never come out."""

    def people(self) -> list[Person]: ...
    def get(self, person_id: str) -> Person:
        """NotFoundError if there is none."""
        ...

    def create(self, person: Person, temporary_password: str) -> Person:
        """A new account with its role; UsernameTakenError if the name is in use. ``person.id`` is ignored."""
        ...

    def set_role(self, person_id: str, role: str) -> None:
        """The person's only panel role from now on."""
        ...

    def set_enabled(self, person_id: str, enabled: bool) -> None: ...
    def set_temporary_password(self, person_id: str, password: str) -> None:
        """Must be changed at the next sign-in."""
        ...

    def sign_out(self, person_id: str) -> None:
        """End the person's sessions at the identity provider."""
        ...
