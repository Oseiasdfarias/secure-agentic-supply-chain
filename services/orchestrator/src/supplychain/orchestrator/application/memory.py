"""Conversation memory in the shape of AgentCore Memory (lab challenge E).

Short-term: raw events (turns) per actor and session, expiring after the memory's event expiry.
Long-term: records extracted asynchronously from events by strategies, stored per namespace.
Everything stored here is already pseudonymized: memory is outside the trust boundary of real values.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Protocol

from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.guardrails.normalize import fold
from supplychain.security.guardrails.pipeline import GuardrailPipeline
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


def namespace(strategy: Strategy, actor_id: str, session_id: str) -> str:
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
    def create_event(self, actor_id: str, session_id: str, turns: Sequence[Turn]) -> None: ...

    def list_events(self, actor_id: str, session_id: str, max_results: int) -> list[Turn]:
        """The last ``max_results`` unexpired turns of the session, oldest first."""
        ...

    def save_records(self, records: Sequence[MemoryRecord]) -> None:
        """Store records; a record equal to one already in its namespace is ignored."""
        ...

    def retrieve_records(self, namespace: str, query: str, top_k: int) -> list[MemoryRecord]:
        """Records of one namespace, most relevant to ``query`` first (newest first on ties)."""
        ...


WORD = re.compile(r"\w{3,}")


def words(text: str) -> set[str]:
    return set(WORD.findall(fold(text)))


def relevance(query: str, content: str) -> int:
    return len(words(query) & words(content))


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
