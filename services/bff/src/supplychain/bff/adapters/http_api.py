"""The BFF's HTTP API (same origin as the panel, so no CORS). The browser holds only a session cookie.

Local-only defences (M7 review):
- **Host and Origin:** only the configured hosts are served and cross-origin POSTs are refused, so a website
  that rebinds its DNS name to 127.0.0.1 can neither start a session nor reveal anything.
- **Load:** one chat in flight per session and a global cap, so one slow model call can't stall the BFF.
- **Reveal:** rate-limited per session (enumerating sequential tokens is slow and audited).
- **Erasure:** rate-limited per session too; the CPF is never echoed, only a receipt and a count.
- **Sign-in (P04):** OIDC code + PKCE run by the BFF; the state is bound to the browser by a short-lived
  SameSite=Lax cookie (login CSRF), the person's tokens never leave the server.
- **Conversations (ADR 0026):** an id names a chat of the signed-in person; anyone else's does not exist.
- **Administration (ADR 0026):** the admin role reaches the people routes and no other; a temporary password
  is answered once, never cached and never logged.
- **Approvals (P04):** only a signed-in supervisor; the gateway checks the person's token again.
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from supplychain.bff.adapters.http_conversations import CONVERSATION_ID, add_conversations
from supplychain.bff.adapters.http_people import add_administration
from supplychain.bff.application.approvals import DecideApproval, ListApprovals
from supplychain.bff.application.conversations import SavedConversations
from supplychain.bff.application.errors import (
    AgentUnavailableError,
    AlreadyDecidedError,
    ApprovalForbiddenError,
    ApprovalsUnavailableError,
    ArgumentsChangedError,
    ErasureForbiddenError,
    IdentityUnavailableError,
    InvalidCpfError,
    LoginExpiredError,
    LoginFailedError,
    NotFoundError,
    RevealForbiddenError,
)
from supplychain.bff.application.login import STATE_TTL_SECONDS, Login, StepUp
from supplychain.bff.application.model import Persona, Session
from supplychain.bff.application.people import ManagePeople
from supplychain.bff.application.sessions import Sessions
from supplychain.bff.application.use_cases import Chat, EraseSubject, Reveal
from supplychain.security.pii.errors import SecurityLayerUnavailableError

COOKIE = "sid"
LOGIN_COOKIE = "login_state"  # SameSite=Lax: it must come back on Keycloak's top-level redirect
ALLOWED_HOSTS = ("localhost", "127.0.0.1")
MAX_CHATS = 8  # concurrent model calls across all sessions
REVEALS_PER_MINUTE = 20
ERASURES_PER_MINUTE = 10
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class StartSession(BaseModel):
    persona: Persona


class ChatRequest(BaseModel):
    prompt: str = Field(max_length=4000)
    conversation_id: str | None = Field(default=None, pattern=CONVERSATION_ID)


class RevealRequest(BaseModel):
    token: str = Field(max_length=40)


class ErasureRequest(BaseModel):
    cpf: str = Field(max_length=40)


class DecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]


@dataclass(frozen=True, slots=True)
class Site:
    provider: str  # the LLM provider: anything but ollama shows the "synthetic data only" notice
    web_dir: Path | None = None  # the built panel, served on the same origin
    allowed_hosts: tuple[str, ...] = ALLOWED_HOSTS
    persona_picker: bool = False  # dev only: choose a persona without signing in (no approvals then)


@dataclass(frozen=True, slots=True)
class People:
    """Sign-in of a person and the supervisor's decisions (P04)."""

    login: Login
    list_approvals: ListApprovals
    decide_approval: DecideApproval


@dataclass(frozen=True, slots=True)
class Features:
    erase: EraseSubject | None = None
    people: People | None = None
    conversations: SavedConversations | None = None
    manage: ManagePeople | None = None


class Limits:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._chatting: set[str] = set()
        self._reveals: dict[str, deque[float]] = {}
        self._erasures: dict[str, deque[float]] = {}

    @contextmanager
    def chat(self, session_id: str) -> Iterator[None]:
        self.acquire(session_id)
        try:
            yield
        finally:
            self.release(session_id)

    def acquire(self, session_id: str) -> None:
        with self._lock:
            if session_id in self._chatting:
                raise HTTPException(429, "one question at a time")
            if len(self._chatting) >= MAX_CHATS:
                raise HTTPException(503, "busy, try again shortly")
            self._chatting.add(session_id)

    def release(self, session_id: str) -> None:
        with self._lock:
            self._chatting.discard(session_id)

    def reveal(self, session_id: str) -> None:
        self._per_minute(self._reveals, session_id, REVEALS_PER_MINUTE, "too many reveals")

    def erasure(self, session_id: str) -> None:
        self._per_minute(self._erasures, session_id, ERASURES_PER_MINUTE, "too many erasures")

    def _per_minute(self, log: dict[str, deque[float]], session_id: str, limit: int, detail: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = log.setdefault(session_id, deque())
            while recent and recent[0] < now - 60:
                recent.popleft()
            if len(recent) >= limit:
                raise HTTPException(429, detail)
            recent.append(now)


def _protect(api: FastAPI, site: Site) -> None:
    """Host allowlist, same-origin writes, security headers, and no cached API answer."""

    @api.middleware("http")
    async def same_origin(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        origin = request.headers.get("origin")
        if (
            request.method not in ("GET", "HEAD")
            and origin
            and urlsplit(origin).hostname not in site.allowed_hosts
        ):
            return JSONResponse({"detail": "cross-origin request refused"}, status_code=403)
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    api.add_middleware(TrustedHostMiddleware, allowed_hosts=list(site.allowed_hosts))


def build_api(
    sessions: Sessions, chat: Chat, reveal: Reveal, site: Site, features: Features | None = None
) -> FastAPI:
    features = features or Features()
    api = FastAPI(title="supply-chain BFF", docs_url=None, redoc_url=None, openapi_url=None)
    limits = Limits()

    _protect(api, site)

    def signed_in(sid: str | None) -> Session:
        session = sessions.get(sid)
        if session is None:
            raise HTTPException(401, "no session")
        return session

    def current(sid: str | None) -> Session:
        """An operator's session: an administrator has no agent, no data and no approvals."""
        session = signed_in(sid)
        if not session.persona.operates:
            raise HTTPException(403, "operators only")
        return session

    @api.get("/api/config")
    async def config() -> dict[str, Any]:
        return {
            "provider": site.provider,
            "synthetic_only": site.provider != "ollama",
            "login": features.people is not None,
            "persona_picker": site.persona_picker,
        }

    if site.persona_picker:

        @api.post("/api/sessions")
        def start(body: StartSession, response: Response) -> dict[str, str]:
            if not body.persona.operates:  # administration always needs a real person
                raise HTTPException(403, "sign in")
            session = sessions.start(body.persona)
            _set_session_cookie(response, session)
            return {"persona": session.persona.value}

    @api.get("/api/me")
    def me(sid: str | None = Cookie(default=None)) -> dict[str, str]:
        session = signed_in(sid)
        return {"username": session.username, "persona": session.persona.value}

    @api.post("/api/chat", response_model=None)
    def ask(body: ChatRequest, sid: str | None = Cookie(default=None)) -> dict[str, Any] | JSONResponse:
        session = current(sid)
        with limits.chat(session.id):
            try:
                reply = chat(session, body.prompt, body.conversation_id)
            except AgentUnavailableError:
                return JSONResponse({"error": "agent unavailable"}, status_code=503)
        return {
            k: reply[k] for k in ("result", "trace", "error") if k in reply
        }  # nothing else passes through

    _add_stream(api, chat, current, limits)

    _add_reveal(api, reveal, current, limits)
    if features.erase is not None:
        _add_erasure(api, features.erase, current, limits)
    if features.people is not None:
        _add_people(api, features.people, current, signed_in)
    if features.conversations is not None:
        add_conversations(api, features.conversations, current)
    if features.manage is not None:
        add_administration(api, features.manage, signed_in)

    @api.get("/ping")
    async def ping() -> dict[str, str]:  # async: never queued behind slow chats on the thread pool
        return {"status": "Healthy"}

    if site.web_dir is not None and site.web_dir.is_dir():
        api.mount("/", StaticFiles(directory=site.web_dir, html=True), name="web")
    return api


def _add_reveal(
    api: FastAPI, reveal: Reveal, current: Callable[[str | None], Session], limits: Limits
) -> None:
    @api.post("/api/reveal")
    def reveal_value(body: RevealRequest, sid: str | None = Cookie(default=None)) -> dict[str, str]:
        session = current(sid)
        limits.reveal(session.id)
        try:
            return {"token": body.token, "value": reveal(session, body.token)}
        except RevealForbiddenError as e:
            raise HTTPException(403, str(e)) from e
        except NotFoundError as e:
            raise HTTPException(404, "not found") from e
        except IdentityUnavailableError as e:
            raise HTTPException(503, "identity provider unavailable") from e
        except SecurityLayerUnavailableError as e:  # fail closed, and say nothing about why
            raise HTTPException(503, "vault unavailable") from e


def _add_erasure(
    api: FastAPI, erase: EraseSubject, current: Callable[[str | None], Session], limits: Limits
) -> None:
    """POST /api/erasures: a supervisor erases a CPF (LGPD). Answers a receipt and a count, never the CPF."""

    @api.post("/api/erasures")
    def erase_subject(body: ErasureRequest, sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = current(sid)
        limits.erasure(session.id)
        try:
            erasure = erase(session, body.cpf)
        except ErasureForbiddenError as e:
            raise HTTPException(403, str(e)) from e
        except InvalidCpfError as e:
            raise HTTPException(400, "invalid CPF") from e
        except IdentityUnavailableError as e:
            raise HTTPException(503, "identity provider unavailable") from e
        except SecurityLayerUnavailableError as e:
            raise HTTPException(503, "vault unavailable") from e
        except AgentUnavailableError as e:
            raise HTTPException(503, "memory unavailable: nothing was erased for that actor, retry") from e
        return {
            "receipt": erasure.receipt,
            "removed": erasure.removed,
            "memory_removed": erasure.memory_removed,
        }


class _ReleasingStream(StreamingResponse):
    """Frees the session's chat slot however the response ends: finished, failed, or the browser gone,
    even before the first byte (a generator that never started would never reach its own ``finally``)."""

    def __init__(self, content: Iterator[str], release: Callable[[], None], **kwargs: Any) -> None:
        super().__init__(content, **kwargs)
        self._release = release

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._release()


def _add_stream(api: FastAPI, chat: Chat, current: Callable[[str | None], Session], limits: Limits) -> None:
    @api.post("/api/chat/stream")
    def ask_stream(body: ChatRequest, sid: str | None = Cookie(default=None)) -> StreamingResponse:
        """P07: Server-Sent Events, one typed event per step, the answer only in the last (``final``)."""
        session = current(sid)
        limits.acquire(session.id)  # refused before the stream starts: a plain 429/503

        def events() -> Iterator[str]:
            for kind, data in chat.stream(session, body.prompt, body.conversation_id):
                yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"

        return _ReleasingStream(
            events(),
            release=lambda: limits.release(session.id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store"},
        )


def _set_session_cookie(response: Response, session: Session) -> None:
    response.set_cookie(COOKIE, session.id, httponly=True, samesite="strict", secure=False, path="/api")


def _add_people(
    api: FastAPI,
    people: People,
    current: Callable[[str | None], Session],
    signed_in: Callable[[str | None], Session],
) -> None:
    """Sign-in, sign-out and the supervisor's decisions on pending writes."""

    def to_idp(state: str, url: str) -> RedirectResponse:
        response = RedirectResponse(url, status_code=302)
        response.set_cookie(
            LOGIN_COOKIE,
            state,
            httponly=True,
            samesite="lax",
            secure=False,
            path="/api",
            max_age=STATE_TTL_SECONDS,
        )
        return response

    @api.get("/api/login")
    def login() -> RedirectResponse:
        return to_idp(*people.login.begin())

    @api.get("/api/callback", response_model=None)
    def callback(
        code: str = "", state: str = "", login_state: str | None = Cookie(default=None)
    ) -> RedirectResponse | JSONResponse:
        failed = JSONResponse({"detail": "sign-in failed"}, status_code=400)
        failed.delete_cookie(LOGIN_COOKIE, path="/api")
        if not state or not code or login_state != state:
            return failed
        try:
            session = people.login.complete(state, code)
        except LoginFailedError:
            return failed
        if isinstance(session, StepUp):  # a supervisor: one silent hop more, for the approve scope
            return to_idp(session.state, session.url)
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie(LOGIN_COOKIE, path="/api")
        _set_session_cookie(response, session)
        return response

    @api.post("/api/logout")
    def logout(response: Response, sid: str | None = Cookie(default=None)) -> dict[str, str]:
        session = signed_in(sid)
        url = people.login.logout(session.id)
        response.delete_cookie(COOKIE, path="/api")
        return {"logout_url": url}

    @api.get("/api/approvals")
    def approvals(sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = current(sid)
        with _approval_errors():
            return {"approvals": people.list_approvals(session)}

    @api.post("/api/approvals/{approval_id}")
    def decide(
        approval_id: str, body: DecisionRequest, sid: str | None = Cookie(default=None)
    ) -> dict[str, Any]:
        session = current(sid)
        with _approval_errors():
            return people.decide_approval(session, approval_id, body.decision)


@contextmanager
def _approval_errors() -> Iterator[None]:
    try:
        yield
    except ApprovalForbiddenError as e:
        raise HTTPException(403, str(e)) from e
    except LoginExpiredError as e:
        raise HTTPException(401, "sign in again") from e
    except NotFoundError as e:
        raise HTTPException(404, "not found or expired") from e
    except AlreadyDecidedError as e:
        raise HTTPException(409, "already decided") from e
    except ArgumentsChangedError as e:
        raise HTTPException(409, str(e)) from e
    except (IdentityUnavailableError, ApprovalsUnavailableError) as e:
        raise HTTPException(503, "approvals unavailable") from e
