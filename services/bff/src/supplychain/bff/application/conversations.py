"""The signed-in operator's saved conversations, kept by the orchestrator next to the agent's memory."""

from __future__ import annotations

from typing import Any

from supplychain.bff.application.errors import (
    AgentUnavailableError,
    InvalidTitleError,
    NotFoundError,
    OperatorsOnlyError,
)
from supplychain.bff.application.model import Session
from supplychain.bff.application.ports import Orchestrator, TokenProvider
from supplychain.bff.application.use_cases import asker_of

NOT_FOUND = "conversation not found"
MAX_TITLE = 80


class SavedConversations:
    def __init__(self, tokens: TokenProvider, orchestrator: Orchestrator) -> None:
        self._tokens = tokens
        self._orchestrator = orchestrator

    def latest(self, session: Session) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = self._request(session, "conversations", op="list")
        return found

    def read(self, session: Session, conversation_id: str) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = self._request(session, "messages", op="read", id=conversation_id)
        return messages

    def rename(self, session: Session, conversation_id: str, title: str) -> str:
        """The title as stored: personal data typed into it comes back as a pseudonym."""
        if not title.strip() or len(title) > MAX_TITLE:
            raise InvalidTitleError
        return str(self._request(session, "title", op="rename", id=conversation_id, title=title))

    def delete(self, session: Session, conversation_id: str) -> None:
        self._request(session, "deleted", op="delete", id=conversation_id)

    def _request(self, session: Session, answer: str, **request: str) -> Any:
        if not session.username or not session.persona.operates:
            raise OperatorsOnlyError
        try:
            body = self._orchestrator.conversations(asker_of(self._tokens, session), request)
        except Exception as e:
            raise AgentUnavailableError from e
        if body.get("error") == NOT_FOUND:
            raise NotFoundError
        if answer not in body:
            raise AgentUnavailableError
        return body[answer]
