"""Inbound adapter: the AgentCore Runtime HTTP contract (POST /invocations, GET /ping, port 8080).

AgentCore Runtime validates the inbound JWT itself (lab challenge B); locally the same check runs in
``BearerAuthMiddleware`` so the handler always receives an authenticated, authorized caller.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable, Iterator
from contextvars import copy_context
from typing import Any

from bedrock_agentcore.runtime import BedrockAgentCoreApp
from bedrock_agentcore.runtime.context import RequestContext

from supplychain.orchestrator.adapters.tracing import TracedAnswerQuestion
from supplychain.orchestrator.application.errors import AgentUnavailableError, InvalidPromptError
from supplychain.orchestrator.application.memory import InvalidPurgeError, InvalidSessionError, PurgeMemory
from supplychain.orchestrator.application.progress import streaming
from supplychain.orchestrator.application.use_cases import Answer, AnswerQuestion
from supplychain.security.auth.errors import ForbiddenError
from supplychain.security.auth.middleware import BearerAuthMiddleware
from supplychain.security.auth.ports import TokenVerifier
from supplychain.security.pii.errors import PiiBlockedError, SecurityLayerUnavailableError

logger = logging.getLogger(__name__)

BAD_REQUEST = {"error": "expected a JSON object with a prompt"}
UNAVAILABLE = {"error": "tools or model unavailable"}
FORBIDDEN = {"error": "forbidden"}
SECURITY_DOWN = {"error": "security layer unavailable"}
INTERNAL = {"error": "internal error"}


def _error_payload(error: Exception) -> dict[str, Any] | None:
    """The safe answer for a known failure (never internal details, the prompt or the token)."""
    if isinstance(error, (InvalidPromptError, PiiBlockedError, InvalidSessionError, InvalidPurgeError)):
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
    use_case: AnswerQuestion, verifier: TokenVerifier, purge: PurgeMemory | None = None
) -> BedrockAgentCoreApp:
    answer = TracedAnswerQuestion(use_case)  # one span per request, continuing the caller's trace
    app = BedrockAgentCoreApp()
    app.add_middleware(BearerAuthMiddleware, verifier=verifier)

    @app.entrypoint
    def invoke(
        payload: Any, context: RequestContext
    ) -> dict[str, Any] | Iterator[dict[str, Any]]:  # any JSON value may arrive
        state = context.request.state if context.request is not None else None
        caller, credentials = getattr(state, "principal", None), getattr(state, "credentials", None)
        if caller is None or credentials is None:  # the middleware guarantees both; refuse if bypassed
            return FORBIDDEN
        if purge is not None and isinstance(payload, dict) and "purge" in payload:
            return _purge(purge, caller, payload["purge"])
        if not isinstance(payload, dict) or not isinstance(payload.get("prompt", ""), str):
            return BAD_REQUEST if not isinstance(payload, dict) else {"error": "empty prompt"}
        # AgentCore Runtime passes the conversation id in a header; the SDK exposes it as session_id
        headers = dict(context.request.headers) if context.request is not None else None

        def run() -> Answer:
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
