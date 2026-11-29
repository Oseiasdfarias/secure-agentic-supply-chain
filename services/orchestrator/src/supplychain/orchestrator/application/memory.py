"""Conversation memory in the shape of AgentCore Memory (lab challenge E).

Short-term: raw events (turns) per actor and session, expiring after the memory's event expiry.
Long-term: records extracted asynchronously from events by strategies, stored per namespace.
Everything stored here is already pseudonymized: memory is outside the trust boundary of real values.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Literal, Protocol

from supplychain.security.guardrails.normalize import fold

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
