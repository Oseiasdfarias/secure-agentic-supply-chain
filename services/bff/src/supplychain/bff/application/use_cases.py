"""Chat and Reveal: what the panel can do, on behalf of the session's persona."""

from __future__ import annotations

import logging
from typing import Any

from supplychain.bff.application.errors import (
    AgentUnavailableError,
    IdentityUnavailableError,
    NotFoundError,
    RevealForbiddenError,
)
from supplychain.bff.application.model import Session
from supplychain.bff.application.ports import Orchestrator, TokenProvider
from supplychain.security.auth.model import WRITE
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.pii.model import TOKEN
from supplychain.security.pii.ports import PseudonymVault

audit = logging.getLogger("supplychain.audit")


class Chat:
    def __init__(self, tokens: TokenProvider, orchestrator: Orchestrator) -> None:
        self._tokens = tokens
        self._orchestrator = orchestrator

    def __call__(self, session: Session, prompt: str) -> dict[str, Any]:
        try:
            return self._orchestrator.ask(
                prompt.strip(), self._tokens.credentials(session.persona), session.agent_session_id
            )
        except Exception as e:
            raise AgentUnavailableError from e


class Reveal:
    """A human action, never an LLM tool: the real value goes to the supervisor's screen only.

    The persona's own token must carry supplychain/write, and the pseudonym must belong to the persona's
    actor (tokens are actor-scoped). Every reveal is audited, without the value."""

    def __init__(self, tokens: TokenProvider, verifier: TokenVerifier, vault: PseudonymVault) -> None:
        self._tokens = tokens
        self._verifier = verifier
        self._vault = vault

    def __call__(self, session: Session, token: str) -> str:
        try:
            principal = self._verifier.verify(self._tokens.credentials(session.persona).token)
        except Exception as e:  # Keycloak or its keys unreachable: fail closed
            raise IdentityUnavailableError from e
        if not principal.has(WRITE):
            audit.warning("reveal refused for %s: no write scope", principal.client_id)
            raise RevealForbiddenError
        match = TOKEN.fullmatch(token)
        value = self._vault.resolve(principal.client_id, token) if match else None
        if value is None:
            audit.info("reveal miss by %s", principal.client_id)  # enumeration attempts leave a trace
            raise NotFoundError
        audit.info("reveal by %s of a %s pseudonym", principal.client_id, token.strip("<>").rsplit("_", 1)[0])
        return value
