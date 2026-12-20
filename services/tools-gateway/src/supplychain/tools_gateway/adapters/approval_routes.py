"""Human approval routes (P04, ADR 0018): plain HTTP next to the MCP endpoint, never an MCP tool.

Only a person can call them: a token with ``supplychain/approve``, a username, and the ``supervisor`` realm
role. The BFF asks Keycloak for that scope only for a supervisor, in a silent second sign-in hop, so the token
the agent carries (client credentials of a persona) never has it, whatever a document tells the agent."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from supplychain.domain.approval import Decision
from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import APPROVE, SUPERVISOR_ROLE, Principal
from supplychain.security.auth.ports import TokenVerifier
from supplychain.tools_gateway.application.errors import (
    AlreadyDecidedError,
    IntegrityError,
    NotFoundError,
)
from supplychain.tools_gateway.application.use_cases import DecideAction, ListPending

Handler = Callable[[Request, Principal], Awaitable[Response]]
APPROVAL_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")  # what secrets.token_urlsafe gives; never a key path


def approval_routes(list_pending: ListPending, decide: DecideAction, verifier: TokenVerifier) -> list[Route]:
    def guarded(handler: Handler) -> Callable[[Request], Awaitable[Response]]:
        async def endpoint(request: Request) -> Response:
            scheme, _, token = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not token:
                return _error(401, "unauthorized")
            try:  # a JWKS fetch can block: off the event loop
                principal = await run_in_threadpool(verifier.verify, token)
            except InvalidTokenError:
                return _error(401, "unauthorized")
            if not (principal.has(APPROVE) and principal.subject and SUPERVISOR_ROLE in principal.roles):
                return _error(403, "forbidden: requires a supervisor with supplychain/approve")
            return await handler(request, principal)

        return endpoint

    async def listing(_: Request, __: Principal) -> Response:
        views = await run_in_threadpool(list_pending)
        return JSONResponse({"approvals": [v.to_dict() for v in views]})

    async def deciding(request: Request, principal: Principal) -> Response:
        try:
            body = json.loads(await request.body() or b"null")
            decision = Decision(body["decision"])
        except (ValueError, TypeError, KeyError):
            return _error(400, "decision must be 'approve' or 'reject'")
        action_id = request.path_params["action_id"]
        if not APPROVAL_ID.fullmatch(action_id):
            return _error(404, "approval not found or expired")
        try:
            view = await run_in_threadpool(decide, action_id, decision, principal.subject)
        except NotFoundError:
            return _error(404, "approval not found or expired")
        except AlreadyDecidedError:
            return _error(409, "already decided")
        except IntegrityError:
            return _error(409, "approved arguments changed")
        return JSONResponse(view.to_dict())

    return [
        Route("/approvals", guarded(listing), methods=["GET"]),
        Route("/approvals/{action_id}", guarded(deciding), methods=["POST"]),
    ]


def _error(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"error": detail}, status_code=status)
