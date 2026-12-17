"""A person's saved conversations: the memory's events, listed, read back, renamed and deleted.

Nothing new is stored about what was said: a conversation is the session's pseudonymized turns, so it expires
with them and an erasure (LGPD) reaches it too. It belongs to one person: a request without a verified person
has no conversations, and an id that belongs to someone else does not exist.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from supplychain.orchestrator.application.memory import memory_actor, validate_session_id
from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.auth.model import READ, Principal
from supplychain.security.auth.policy import authorize
from supplychain.security.pii.service import Pseudonymizer

MAX_LISTED = 200
MAX_TURNS = 400
MAX_TITLE = 80


@dataclass(frozen=True, slots=True)
class Conversation:
    id: str
    title: str  # the person's own title, else the first question (pseudonymized either way)
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class StoredTurn:
    role: str
    text: str
    at: datetime
    trace: tuple[dict[str, Any], ...] = ()  # the answer's security trace: types and counts, never values


class ConversationStore(Protocol):
    def list_conversations(self, actor_id: str, limit: int) -> list[Conversation]:
        """Unexpired conversations of the actor, latest first."""
        ...

    def read_conversation(self, actor_id: str, session_id: str, limit: int) -> list[StoredTurn]:
        """The last ``limit`` turns, oldest first; empty if the actor has no such conversation."""
        ...

    def rename_conversation(self, actor_id: str, session_id: str, title: str) -> bool: ...
    def delete_conversation(self, actor_id: str, session_id: str) -> bool:
        """Delete its turns, title and summary; facts already learned from it stay in long-term memory."""
        ...

    def align_vault(self, epoch: str) -> None: ...


class ConversationNotFoundError(Exception):
    def __init__(self) -> None:
        super().__init__("conversation not found")


class InvalidTitleError(ValueError):
    def __init__(self) -> None:
        super().__init__(f"a title has 1 to {MAX_TITLE} characters")


class Conversations:
    def __init__(
        self, store: ConversationStore, pseudonymizer: Pseudonymizer, vault_epoch: Callable[[], str]
    ) -> None:
        self._store = store
        self._pseudonymizer = pseudonymizer
        self._vault_epoch = vault_epoch

    def latest(self, caller: Principal) -> list[Conversation]:
        return self._store.list_conversations(self._actor(caller), MAX_LISTED)

    def read(self, caller: Principal, conversation_id: str) -> list[StoredTurn]:
        actor = self._actor(caller)
        turns = self._store.read_conversation(actor, _valid(conversation_id), MAX_TURNS)
        if not turns:
            raise ConversationNotFoundError
        return turns

    def rename(self, caller: Principal, conversation_id: str, title: str) -> str:
        """The stored title: typed by a person, so it may hold personal data and is pseudonymized too."""
        actor, title = self._actor(caller), " ".join(title.split())
        if not 1 <= len(title) <= MAX_TITLE:
            raise InvalidTitleError
        safe = self._pseudonymizer.pseudonymize(title, caller.client_id).text
        if not self._store.rename_conversation(actor, _valid(conversation_id), safe):
            raise ConversationNotFoundError
        return safe

    def delete(self, caller: Principal, conversation_id: str) -> None:
        if not self._store.delete_conversation(self._actor(caller), _valid(conversation_id)):
            raise ConversationNotFoundError

    def _actor(self, caller: Principal) -> str:
        authorize(caller, READ)
        if not caller.subject:
            raise ForbiddenError("a signed-in person")
        self._store.align_vault(self._vault_epoch())
        return memory_actor(caller)


def _valid(conversation_id: str) -> str:
    return validate_session_id(conversation_id) or ""
