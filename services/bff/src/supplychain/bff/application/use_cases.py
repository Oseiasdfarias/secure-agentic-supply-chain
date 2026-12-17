"""Chat, Reveal and EraseSubject: what the panel can do, on behalf of the session's persona."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Iterator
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
from supplychain.bff.application.ports import Asker, Orchestrator, TokenProvider
from supplychain.domain.identifiers import Cpf
from supplychain.security.auth.model import WRITE, Principal
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.pii.canonical import canonical
from supplychain.security.pii.model import TOKEN, PiiType
from supplychain.security.pii.ports import PseudonymEraser, PseudonymVault

audit = logging.getLogger("supplychain.audit")
logger = logging.getLogger(__name__)

# P07: what may cross to the browser while the agent works. Anything else is dropped here, so a new event
# kind or field upstream (a model token, a tool's arguments) cannot leak by accident.
STREAM_FIELDS: dict[str, tuple[str, ...]] = {
    "status": ("stage",),
    "tool_call": ("name",),
    "trace": ("layer", "action", "detail"),
    "final": ("result", "trace", "error", "stopped"),
}
STREAM_FAILED = {"error": "agent unavailable"}


def _allowed(event: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    kind = event.get("type")
    fields = STREAM_FIELDS.get(kind) if isinstance(kind, str) else None
    if fields is None:
        return None
    return str(kind), {k: event[k] for k in fields if k in event}


def asker_of(tokens: TokenProvider, session: Session) -> Asker:
    """The persona's machine token plus the signed-in person, whose memory and conversations these are."""
    return Asker(tokens.credentials(session.persona), session.persona.client_id, session.username)


def _conversation(session: Session, conversation_id: str | None) -> str:
    """The chat to continue. A dev persona-picker session has no person, so it only ever sees its own."""
    return conversation_id if conversation_id and session.username else session.agent_session_id


class Chat:
    def __init__(self, tokens: TokenProvider, orchestrator: Orchestrator) -> None:
        self._tokens = tokens
        self._orchestrator = orchestrator

    def __call__(self, session: Session, prompt: str, conversation_id: str | None = None) -> dict[str, Any]:
        try:
            asker = asker_of(self._tokens, session)
            return self._orchestrator.ask(prompt.strip(), asker, _conversation(session, conversation_id))
        except Exception as e:
            raise AgentUnavailableError from e

    def stream(
        self, session: Session, prompt: str, conversation_id: str | None = None
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        """The whitelisted progress events, then exactly one ``final``, whatever happens upstream."""
        try:
            asker = asker_of(self._tokens, session)
            target = _conversation(session, conversation_id)
            for event in self._orchestrator.ask_stream(prompt.strip(), asker, target):
                allowed = _allowed(event)
                if allowed is None:
                    continue
                yield allowed
                if allowed[0] == "final":
                    return
        except Exception as e:  # the identity provider, the network or the orchestrator failed mid-way
            logger.warning("chat stream failed: %s", type(e).__name__)
        yield "final", STREAM_FAILED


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
            audit.warning("reveal refused for %s: no write scope", _who(principal, session))
            raise RevealForbiddenError
        match = TOKEN.fullmatch(token)
        value = self._vault.resolve(principal.client_id, token) if match else None
        if value is None:
            audit.info("reveal miss by %s", _who(principal, session))  # enumeration attempts leave a trace
            raise NotFoundError
        audit.info(
            "reveal by %s of a %s pseudonym", _who(principal, session), token.strip("<>").rsplit("_", 1)[0]
        )
        return value


@dataclass(frozen=True, slots=True)
class Erasure:
    receipt: str  # quoted back to the data subject and found in the audit log; holds nothing personal
    removed: int  # actors whose token for this CPF was unlinked
    memory_removed: int  # memory events and records that mentioned those tokens, forgotten


class EraseSubject:
    """LGPD Art. 18, VI: unlink a CPF from its pseudonyms, for every actor, on a supervisor's request.

    The vault's HMAC lookup finds the token without scanning any plaintext. Per actor, the order is: find the
    token, make the actor's memory forget it, and only then delete the mapping. A memory failure therefore
    stops the erasure with the mapping intact, and the supervisor can simply retry. Copies in logs and traces
    are orphaned by the deletion, and the token's number is never handed out again. The CPF itself is never
    logged or returned."""

    def __init__(
        self,
        tokens: TokenProvider,
        verifier: TokenVerifier,
        eraser: PseudonymEraser,
        orchestrator: Orchestrator,
        actors: tuple[str, ...],
    ) -> None:
        self._tokens = tokens
        self._verifier = verifier
        self._eraser = eraser
        self._orchestrator = orchestrator
        self._actors = actors

    def __call__(self, session: Session, cpf: str) -> Erasure:
        principal = _principal(self._tokens, self._verifier, session)
        if not principal.has(WRITE):
            audit.warning("erasure refused for %s: no write scope", _who(principal, session))
            raise ErasureForbiddenError
        value = canonical(PiiType.CPF, cpf)
        if not Cpf.is_valid(value):
            raise InvalidCpfError
        receipt = secrets.token_hex(12)
        credentials = self._tokens.credentials(session.persona)
        removed = forgotten = 0
        for actor in self._actors:
            token = self._eraser.lookup(actor, PiiType.CPF, value)
            if token is None:
                continue
            try:
                forgotten += self._orchestrator.purge_memory(
                    credentials, actor, token, session.agent_session_id
                )
            except Exception as e:  # nothing is erased yet for this actor, so a retry finds everything
                audit.warning(
                    "erasure %s by %s: memory purge failed, vault untouched",
                    receipt,
                    _who(principal, session),
                )
                raise AgentUnavailableError from e
            removed += self._eraser.erase(actor, PiiType.CPF, value)
        audit.info(
            "erasure %s by %s: CPF unlinked for %d of %d actors, %d memory items forgotten",
            receipt,
            _who(principal, session),
            removed,
            len(self._actors),
            forgotten,
        )
        return Erasure(receipt, removed, forgotten)


def _who(principal: Principal, session: Session) -> str:
    """For the audit log: the role's client, and the person behind it when one signed in."""
    return f"{principal.client_id} ({session.username})" if session.username else principal.client_id


def _principal(tokens: TokenProvider, verifier: TokenVerifier, session: Session) -> Principal:
    try:
        return verifier.verify(tokens.credentials(session.persona).token)
    except Exception as e:  # Keycloak or its keys unreachable: fail closed
        raise IdentityUnavailableError from e
