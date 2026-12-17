"""Conversation memory in the shape of AgentCore Memory (lab challenge E).

Short-term: raw events (turns) per actor and session, expiring after the memory's event expiry.
Long-term: records extracted asynchronously from events by strategies, stored per namespace.
Everything stored here is already pseudonymized: memory is outside the trust boundary of real values.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Protocol

from supplychain.security.auth.model import WRITE, Principal
from supplychain.security.auth.policy import authorize
from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.guardrails.normalize import fold
from supplychain.security.guardrails.pipeline import GuardrailPipeline
from supplychain.security.pii.model import TOKEN
from supplychain.security.pii.service import Pseudonymizer

Role = Literal["user", "assistant"]


class Strategy(StrEnum):
    SEMANTIC = "semantic"
    PREFERENCES = "preferences"
    SUMMARY = "summary"


NAMESPACES = {
    Strategy.SEMANTIC: "supplychain/user/{actorId}/semantic",
    Strategy.PREFERENCES: "supplychain/user/{actorId}/preferences",
    Strategy.SUMMARY: "supplychain/user/{actorId}/session/{sessionId}/summary",
}


ACTOR_ID = re.compile(r"[A-Za-z0-9_.@-]{1,128}")  # client, or client@person; never '/' or '{…}'


def memory_actor(caller: Principal) -> str:
    """Whose memory this is: the person, when the BFF vouched for one, inside the persona's client.

    The client stays in the key because pseudonyms are numbered per client (the gateway resolves them with the
    machine token): the same <CPF_1> means another customer under another role."""
    return f"{caller.client_id}@{caller.subject}" if caller.subject else caller.client_id


def namespace(strategy: Strategy, actor_id: str, session_id: str) -> str:
    if not ACTOR_ID.fullmatch(actor_id):
        raise ValueError("invalid actor id for a memory namespace")
    return NAMESPACES[strategy].replace("{actorId}", actor_id).replace("{sessionId}", session_id)


@dataclass(frozen=True, slots=True)
class Turn:
    role: Role
    text: str


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    namespace: str
    strategy: Strategy
    content: str
    created_at: datetime


class MemoryStore(Protocol):
    def create_event(
        self, actor_id: str, session_id: str, turns: Sequence[Turn], trace: Sequence[TraceEvent] = ()
    ) -> None:
        """Store the turns of one exchange; ``trace`` is what the security layers did for its answer."""
        ...

    def list_events(self, actor_id: str, session_id: str, max_results: int) -> list[Turn]:
        """The last ``max_results`` unexpired turns of the session, oldest first."""
        ...

    def save_records(self, records: Sequence[MemoryRecord]) -> None:
        """Store records; a record equal to one already in its namespace is ignored."""
        ...

    def retrieve_records(self, namespace: str, query: str, top_k: int) -> list[MemoryRecord]:
        """Records of one namespace, most relevant to ``query`` first (newest first on ties)."""
        ...

    def purge_token(self, actor_id: str, token: str) -> int:
        """Delete the events and records that mention ``token``, of the actor and of every person under it
        (``actor`` and ``actor@…``: they share the client's pseudonyms); how many were removed."""
        ...

    def align_vault(self, epoch: str) -> None:
        """If the vault was emptied since the last call, unlink the pseudonyms stored before: their numbers
        will be given to other people."""
        ...


WORD = re.compile(r"\w{3,}")


def words(text: str) -> set[str]:
    return set(WORD.findall(fold(text)))


def relevance(query: str, content: str) -> int:
    return len(words(query) & words(content))


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text (P08: bge-m3 on Ollama)."""
        ...


SIMILAR = 0.92  # cosine from which a new fact is the same as a stored one (P08, ADR 0024: measured)
# what a fact is about: words with a digit (S001, SKU-0013, pseudonym tokens, years) and capitalised names
# past the start of a sentence. bge-m3 scores "fornecedor S001 atrasa" vs "fornecedor S002 atrasa" 0.93
IDENTIFIER = re.compile(r"\b[\w-]*\d[\w-]*\b")
NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-ZÀ-Ý][\wÀ-ÿ]+(?![\w-])")


def identifiers(text: str) -> frozenset[str]:
    found = IDENTIFIER.findall(text) + [m.group() for m in NAME.finditer(text.strip())]
    return frozenset(w.casefold() for w in found)


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    return dot / norm if norm else 0.0


def consolidates(similarity: float, new: str, old: str) -> bool:
    """A new fact replaces a stored one when it says the same thing about the same things."""
    return similarity >= SIMILAR and identifiers(new) == identifiers(old)


EXTRACTION_WINDOW = 20  # turns of the session read by one extraction


class MemoryExtractor(Protocol):
    def extract(self, turns: Sequence[Turn]) -> list[tuple[Strategy, str]]:
        """Long-term items (strategy, text) worth keeping from a conversation."""
        ...


class ExtractMemories:
    """Events → long-term records. A record is untrusted model output: it passes the output guardrail
    (blocked or prompt-attack flagged → dropped) and the pseudonymizer before it is stored, because it
    will be put back into future prompts (memory poisoning)."""

    def __init__(
        self,
        store: MemoryStore,
        extractor: MemoryExtractor,
        pseudonymizer: Pseudonymizer,
        guardrail: GuardrailPipeline,
    ) -> None:
        self._store = store
        self._extractor = extractor
        self._pseudonymizer = pseudonymizer
        self._guardrail = guardrail

    def __call__(self, actor_id: str, session_id: str) -> list[TraceEvent]:
        turns = self._store.list_events(actor_id, session_id, EXTRACTION_WINDOW)
        if not turns:
            return []
        try:
            items = self._extractor.extract(turns)
        except Exception as e:  # a broken extractor loses this extraction, never the conversation
            return [TraceEvent("memory", "extraction_failed", type(e).__name__)]
        trace: list[TraceEvent] = []
        records: list[MemoryRecord] = []
        now = datetime.now(UTC)
        for strategy, text in items:
            checked = self._guardrail.run(text)
            if checked.blocked or any(e.action == "flagged" for e in checked.trace):
                trace.append(TraceEvent("memory", "dropped", strategy.value))
                continue
            safe = self._pseudonymizer.pseudonymize(checked.text, actor_id).text
            records.append(MemoryRecord(namespace(strategy, actor_id, session_id), strategy, safe, now))
        self._store.save_records(records)
        if records:
            trace.append(TraceEvent("memory", "extracted", f"{len(records)} records"))
        return trace


SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
HISTORY_TURNS = 10
TOP_K = 5


class InvalidPurgeError(ValueError):
    pass


class InvalidSessionError(ValueError):
    def __init__(self) -> None:
        super().__init__("invalid session id")


def validate_session_id(session_id: str | None) -> str | None:
    if session_id is None:
        return None
    if not SESSION_ID.fullmatch(session_id):
        raise InvalidSessionError
    return session_id


@dataclass(frozen=True, slots=True)
class AgentContext:
    """What the agent knows about this run: the session's turns and long-term notes (all pseudonymized), and
    the question's idempotency key, sent to the gateway with every tool call (P12)."""

    history: tuple[Turn, ...] = ()
    notes: tuple[str, ...] = ()
    request_key: str = ""
    model_alias: str = ""  # P11: the model this question may use, chosen by data classification ("": default)
    actor: str = ""  # P11: who asks (the token's client id), for cost attribution at the model gateway


class ExtractionScheduler(Protocol):
    def schedule(self, actor_id: str, session_id: str) -> None:
        """Run long-term extraction for this session later (asynchronously, like AgentCore)."""
        ...


class ConversationMemory:
    """Short-term history for the session plus long-term records for the actor. Memory is a convenience,
    not a security layer: if the store fails, the answer goes on without memory (and the trace says so)."""

    def __init__(
        self,
        store: MemoryStore,
        scheduler: ExtractionScheduler,
        history_turns: int = HISTORY_TURNS,
        top_k: int = TOP_K,
        *,
        vault_epoch: Callable[[], str] | None = None,
    ) -> None:
        self._vault_epoch = vault_epoch
        self._store = store
        self._scheduler = scheduler
        self._history_turns = history_turns
        self._top_k = top_k

    def recall(
        self, actor_id: str, session_id: str | None, query: str
    ) -> tuple[AgentContext, list[TraceEvent]]:
        try:
            if self._vault_epoch is not None:
                self._store.align_vault(self._vault_epoch())
            history = self._store.list_events(actor_id, session_id, self._history_turns) if session_id else []
            strategies = [Strategy.PREFERENCES, Strategy.SEMANTIC] + (
                [Strategy.SUMMARY] if session_id else []
            )
            notes: list[str] = []
            for strategy in strategies:
                ns = namespace(strategy, actor_id, session_id or "")
                notes += [r.content for r in self._store.retrieve_records(ns, query, self._top_k)]
        except Exception as e:
            return AgentContext(), [TraceEvent("memory", "unavailable", type(e).__name__)]
        if not history and not notes:
            return AgentContext(), []
        detail = f"{len(history)} turns, {len(notes)} records"
        return AgentContext(tuple(history), tuple(notes)), [TraceEvent("memory", "recalled", detail)]

    def remember(
        self,
        actor_id: str,
        session_id: str | None,
        user_text: str,
        reply: str,
        trace: Sequence[TraceEvent] = (),
    ) -> list[TraceEvent]:
        if session_id is None:  # events belong to a session (AgentCore requires one)
            return []
        stored = TraceEvent("memory", "stored", "1 event")
        try:
            turns = [Turn("user", user_text), Turn("assistant", reply)]
            self._store.create_event(actor_id, session_id, turns, (*trace, stored))
            self._scheduler.schedule(actor_id, session_id)
        except Exception as e:
            return [TraceEvent("memory", "unavailable", type(e).__name__)]
        return [stored]


class PurgeMemory:
    """Erasure on request, memory side: forget everything the actor's memory says about one pseudonym.

    Needs the write scope (a supervisor's token). The token is checked against the pseudonym format and the
    actor against the client-id format, so the call can't be used as a wildcard delete."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def __call__(self, caller: Principal, actor_id: str, token: str) -> int:
        authorize(caller, WRITE)
        if not ACTOR_ID.fullmatch(actor_id) or not TOKEN.fullmatch(token):
            raise InvalidPurgeError("invalid actor or pseudonym")
        return self._store.purge_token(actor_id, token)
