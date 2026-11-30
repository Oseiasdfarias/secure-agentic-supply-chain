"""The BFF's HTTP API (same origin as the panel, so no CORS). The browser holds only a session cookie."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from supplychain.bff.application.errors import AgentUnavailableError, NotFoundError, RevealForbiddenError
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, Reveal
from supplychain.security.pii.errors import SecurityLayerUnavailableError

COOKIE = "sid"


class StartSession(BaseModel):
    persona: Persona


class ChatRequest(BaseModel):
    prompt: str = Field(max_length=4000)


class RevealRequest(BaseModel):
    token: str = Field(max_length=40)


def build_api(
    sessions: Sessions, chat: Chat, reveal: Reveal, provider: str, web_dir: Path | None = None
) -> FastAPI:
    api = FastAPI(title="supply-chain BFF", docs_url=None, redoc_url=None, openapi_url=None)

    def current(sid: str | None) -> Session:
        session = sessions.get(sid)
        if session is None:
            raise HTTPException(401, "no session")
        return session

    @api.get("/api/config")
    def config() -> dict[str, Any]:
        return {"provider": provider, "synthetic_only": provider != "ollama"}

    @api.post("/api/sessions")
    def start(body: StartSession, response: Response) -> dict[str, str]:
        session = sessions.start(body.persona)
        response.set_cookie(COOKIE, session.id, httponly=True, samesite="strict", secure=False, path="/api")
        return {"persona": session.persona.value}

    @api.post("/api/chat", response_model=None)
    def ask(body: ChatRequest, sid: str | None = Cookie(default=None)) -> dict[str, Any] | JSONResponse:
        session = current(sid)
        try:
            return chat(session, body.prompt)
        except AgentUnavailableError:
            return JSONResponse({"error": "agent unavailable"}, status_code=503)

    @api.post("/api/reveal")
    def reveal_value(body: RevealRequest, sid: str | None = Cookie(default=None)) -> dict[str, str]:
        session = current(sid)
        try:
            return {"token": body.token, "value": reveal(session, body.token)}
        except RevealForbiddenError as e:
            raise HTTPException(403, str(e)) from e
        except NotFoundError as e:
            raise HTTPException(404, "not found") from e
        except SecurityLayerUnavailableError as e:  # fail closed, and say nothing about why
            raise HTTPException(503, "vault unavailable") from e

    @api.get("/ping")
    def ping() -> dict[str, str]:
        return {"status": "Healthy"}

    if web_dir is not None and web_dir.is_dir():
        api.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    return api
