"""Inbound adapter: the AgentCore Runtime HTTP contract (POST /invocations, GET /ping, port 8080).

AgentCore Runtime validates the inbound JWT itself (lab challenge B); locally the same check runs in
``BearerAuthMiddleware`` so the handler always receives an authenticated, authorized caller.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable, Iterator, Mapping
from contextvars import copy_context
from dataclasses import replace
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from bedrock_agentcore.runtime.context import RequestContext

from supplychain.orchestrator.adapters.tracing import TracedAnswerQuestion
from supplychain.orchestrator.application.conversations import (
    ConversationNotFoundError,
    Conversations,
    InvalidTitleError,
)
from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.memory import InvalidPurgeError, InvalidSessionError, PurgeMemory
from supplychain.orchestrator.application.progress import streaming
from supplychain.orchestrator.application.use_cases import Answer, AnswerQuestion
from supplychain.security.auth.errors import ForbiddenError, InvalidTokenError
from supplychain.security.auth.middleware import BearerAuthMiddleware
from supplychain.security.auth.model import Principal
from supplychain.security.auth.person import PERSON_HEADER, PersonAssertions
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.pii.errors import PiiBlockedError, SecurityLayerUnavailableError

logger = logging.getLogger(__name__)

BAD_REQUEST = {"error": "expected a JSON object with a prompt"}
UNAVAILABLE = {"error": "tools or model unavailable"}
FORBIDDEN = {"error": "forbidden"}
SECURITY_DOWN = {"error": "security layer unavailable"}
INTERNAL = {"error": "internal error"}
CLIENT_ERRORS = (
    InvalidPromptError,
    PiiBlockedError,
    InvalidSessionError,
    InvalidPurgeError,
    ConversationNotFoundError,
    InvalidTitleError,
)


def _error_payload(error: Exception) -> dict[str, Any] | None:
    """The safe answer for a known failure (never internal details, the prompt or the token)."""
    if isinstance(error, CLIENT_ERRORS):
        return {"error": str(error)}
    if isinstance(error, ForbiddenError):
        return FORBIDDEN
    if isinstance(error, SecurityLayerUnavailableError):
        logger.error("security layer unavailable")  # the vault or the detector failed: fail closed
        return SECURITY_DOWN
    if isinstance(error, AgentUnavailableError):
        cause = error.__cause__  # log the cause for operators; never the prompt or the token
        logger.error("agent unavailable: %s", type(cause).__name__, exc_info=cause)
        return UNAVAILABLE
    return None


def _purge(purge: PurgeMemory, caller: Any, request: Any) -> dict[str, Any]:
    """``{"purge": {"actor": …, "token": …}}``: erasure on request, memory side (write scope only)."""
    if not isinstance(request, dict) or not all(isinstance(request.get(k), str) for k in ("actor", "token")):
        return BAD_REQUEST
    try:
        return {"purged": purge(caller, request["actor"], request["token"])}
    except Exception as e:
        known = _error_payload(e)
        if known is None:
            raise
        return known


def _conversations(use: Conversations, caller: Principal, request: Any) -> dict[str, Any]:
    """``{"conversations": {"op": "list" | "read" | "rename" | "delete", "id": …, "title": …}}``."""
    fields = request if isinstance(request, dict) else {}
    operation = (fields.get("op"), fields.get("id"), fields.get("title"))
    try:
        match operation:
            case ("list", _, _):
                found = [
                    {"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()}
                    for c in use.latest(caller)
                ]
                body: dict[str, Any] = {"conversations": found}
            case ("read", str(target), _):
                turns = [
                    {"role": t.role, "text": t.text, "at": t.at.isoformat(), "trace": list(t.trace)}
                    for t in use.read(caller, target)
                ]
                body = {"messages": turns}
            case ("rename", str(target), str(title)):
                body = {"title": use.rename(caller, target, title)}
            case ("delete", str(target), _):
                use.delete(caller, target)
                body = {"deleted": True}
            case _:
                body = BAD_REQUEST
    except Exception as e:
        known = _error_payload(e)
        if known is None:
            raise
        return known
    return body


def _with_person(
    caller: Principal, headers: Mapping[str, str], people: PersonAssertions | None
) -> Principal | None:
    """The caller with the person the BFF vouches for, or none; None if the statement does not hold.

    A machine token's own username is never a person, so it is dropped here."""
    assertion = headers.get(PERSON_HEADER.lower())
    if assertion is None:
        return replace(caller, subject="")
    if people is None:
        return None
    try:
        return replace(caller, subject=people.verify(assertion, caller.client_id))
    except InvalidTokenError:
        return None


def _final(reply: Answer) -> dict[str, Any]:
    body: dict[str, Any] = {"result": reply.text, "trace": [event.to_dict() for event in reply.trace]}
    stopped = [e.detail for e in reply.trace if e.layer == "budget" and e.action == "stopped"]
    if stopped:
        body["stopped"] = stopped[0]
    return body


def _stream(run: Callable[[], Answer]) -> Iterator[dict[str, Any]]:
    """P07: progress events as they happen, then exactly one ``final`` (the answer or a safe error).

    The use case runs in its own thread with a copy of this context (the trace span, the caller); the
    generator relays what it emits. If the client goes away, the generator is closed and the run finishes
    on its own, with nobody listening: a request already inside the model is not cut mid-call.
    """
    events: queue.Queue[dict[str, Any] | None] = queue.Queue()
    outcome: dict[str, Any] = {}

    def work() -> None:
        try:
            with streaming(lambda kind, data: events.put({"type": kind, **data})):
                outcome.update(_final(run()))
        except Exception as e:
            known = _error_payload(e)
            if known is None:
                logger.exception("unexpected failure in a streamed answer")
            outcome.update(known or INTERNAL)
        finally:
            events.put(None)

    threading.Thread(target=copy_context().run, args=(work,), daemon=True).start()
    while (event := events.get()) is not None:
        yield event
    yield {"type": "final", **outcome}


def build_app(
    use_case: AnswerQuestion,
    verifier: TokenVerifier,
    purge: PurgeMemory | None = None,
    conversations: Conversations | None = None,
    people: PersonAssertions | None = None,
) -> BedrockAgentCoreApp:
    answer = TracedAnswerQuestion(use_case)  # one span per request, continuing the caller's trace
    app = BedrockAgentCoreApp()
    app.add_middleware(BearerAuthMiddleware, verifier=verifier)

    def side_request(caller: Principal, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Requests about the memory rather than to the agent; None for a question."""
        if conversations is not None and "conversations" in payload:
            return _conversations(conversations, caller, payload["conversations"])
        if purge is not None and "purge" in payload:
            return _purge(purge, caller, payload["purge"])
        return None

    @app.entrypoint
    def invoke(
        payload: Any, context: RequestContext
    ) -> dict[str, Any] | Iterator[dict[str, Any]]:  # any JSON value may arrive
        state = context.request.state if context.request is not None else None
        caller, credentials = getattr(state, "principal", None), getattr(state, "credentials", None)
        headers = dict(context.request.headers) if context.request is not None else {}
        # the middleware guarantees both; refuse if bypassed
        caller = _with_person(caller, headers, people) if caller is not None else None
        if caller is None or credentials is None:
            return FORBIDDEN
        if isinstance(payload, dict) and (housekeeping := side_request(caller, payload)) is not None:
            return housekeeping
        if not isinstance(payload, dict) or not isinstance(payload.get("prompt", ""), str):
            return BAD_REQUEST if not isinstance(payload, dict) else {"error": "empty prompt"}

        def run() -> Answer:
            # AgentCore Runtime passes the conversation id in a header; the SDK exposes it as session_id
            return answer(payload.get("prompt", ""), caller, credentials, context.session_id, headers)

        if payload.get("stream") is True:  # a generator: the SDK sends it as Server-Sent Events
            return _stream(run)
        try:
            reply = run()
        except Exception as e:
            known = _error_payload(e)
            if known is None:
                raise
            return known
        return _final(reply)

    return app
