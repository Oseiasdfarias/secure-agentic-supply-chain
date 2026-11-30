"""Chat, Reveal and EraseSubject: what the panel can do, on behalf of the session's persona."""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from typing import Any

from supplychain.bff.application.errors import (
    AgentUnavailableError,
    ErasureForbiddenError,
    IdentityUnavailableError,
    InvalidCpfError,
    NotFoundError,
    RevealForbiddenError,
)
from supplychain.bff.application.model import Session
from supplychain.bff.application.ports import Orchestrator, TokenProvider
from supplychain.domain.identifiers import Cpf
from supplychain.security.auth.model import WRITE, Principal
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.pii.canonical import canonical
from supplychain.security.pii.model import TOKEN, PiiType
from supplychain.security.pii.ports import PseudonymEraser, PseudonymVault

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
        principal = _principal(self._tokens, self._verifier, session)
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


@dataclass(frozen=True, slots=True)
class Erasure:
    receipt: str  # quoted back to the data subject and found in the audit log; holds nothing personal
    removed: int  # actors whose token for this CPF was unlinked


class EraseSubject:
    """LGPD Art. 18, VI: unlink a CPF from its pseudonyms, for every actor, on a supervisor's request.

    The vault's HMAC lookup finds the token without scanning any plaintext. Deleting the mapping orphans
    every copy of that token in memory, logs and traces: none of them leads back to the person any more,
    and the token's number is never handed out again. The CPF itself is never logged or returned."""

    def __init__(
        self, tokens: TokenProvider, verifier: TokenVerifier, eraser: PseudonymEraser, actors: tuple[str, ...]
    ) -> None:
        self._tokens = tokens
        self._verifier = verifier
        self._eraser = eraser
        self._actors = actors

    def __call__(self, session: Session, cpf: str) -> Erasure:
        principal = _principal(self._tokens, self._verifier, session)
        if not principal.has(WRITE):
            audit.warning("erasure refused for %s: no write scope", principal.client_id)
            raise ErasureForbiddenError
        value = canonical(PiiType.CPF, cpf)
        if not Cpf.is_valid(value):
            raise InvalidCpfError
        receipt = secrets.token_hex(12)
        removed = sum(self._eraser.erase(actor, PiiType.CPF, value) for actor in self._actors)
        audit.info(
            "erasure %s by %s: CPF unlinked for %d of %d actors",
            receipt,
            principal.client_id,
            removed,
            len(self._actors),
        )
        return Erasure(receipt, removed)


def _principal(tokens: TokenProvider, verifier: TokenVerifier, session: Session) -> Principal:
    try:
        return verifier.verify(tokens.credentials(session.persona).token)
    except Exception as e:  # Keycloak or its keys unreachable: fail closed
        raise IdentityUnavailableError from e
