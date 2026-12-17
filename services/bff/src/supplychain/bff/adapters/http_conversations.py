"""Routes of the signed-in operator's saved conversations."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import Cookie, FastAPI, HTTPException
from fastapi import Path as PathParam
from pydantic import BaseModel, Field

from supplychain.bff.application.conversations import SavedConversations
from supplychain.bff.application.errors import (
    AgentUnavailableError,
    InvalidTitleError,
    NotFoundError,
    OperatorsOnlyError,
)
from supplychain.bff.application.model import Session

CONVERSATION_ID = r"^[A-Za-z0-9_-]{16,64}$"  # chosen by the panel (a UUID); it opens only its owner's chats


class RenameRequest(BaseModel):
    title: str = Field(max_length=200)


def add_conversations(
    api: FastAPI, saved: SavedConversations, current: Callable[[str | None], Session]
) -> None:
    @contextmanager
    def errors() -> Iterator[None]:
        try:
            yield
        except OperatorsOnlyError as e:
            raise HTTPException(403, "sign in to keep conversations") from e
        except NotFoundError as e:
            raise HTTPException(404, "conversation not found") from e
        except InvalidTitleError as e:
            raise HTTPException(422, "a title has 1 to 80 characters") from e
        except AgentUnavailableError as e:
            raise HTTPException(503, "conversations unavailable") from e

    chosen = PathParam(pattern=CONVERSATION_ID)

    @api.get("/api/conversations")
    def latest(sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = current(sid)
        with errors():
            return {"conversations": saved.latest(session)}

    @api.get("/api/conversations/{conversation_id}")
    def read(conversation_id: str = chosen, sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = current(sid)
        with errors():
            return {"messages": saved.read(session, conversation_id)}

    @api.post("/api/conversations/{conversation_id}")
    def rename(
        body: RenameRequest, conversation_id: str = chosen, sid: str | None = Cookie(default=None)
    ) -> dict[str, str]:
        session = current(sid)
        with errors():
            return {"title": saved.rename(session, conversation_id, body.title)}

    @api.delete("/api/conversations/{conversation_id}")
    def delete(conversation_id: str = chosen, sid: str | None = Cookie(default=None)) -> dict[str, bool]:
        session = current(sid)
        with errors():
            saved.delete(session, conversation_id)
        return {"deleted": True}
