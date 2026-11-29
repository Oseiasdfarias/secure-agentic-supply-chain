"""Glue between our TokenVerifier and the MCP SDK's bearer auth, plus per-tool scope checks."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any, ParamSpec

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken

from supplychain.security.auth.errors import ForbiddenError, InvalidTokenError
from supplychain.security.auth.model import Principal
from supplychain.security.auth.policy import authorize
from supplychain.security.auth.ports import TokenVerifier

P = ParamSpec("P")


class McpTokenVerifier:
    """Adapts our verifier to the SDK protocol (``async verify_token -> AccessToken | None``)."""

    def __init__(self, verifier: TokenVerifier) -> None:
        self._verifier = verifier

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            # verify() may wait on the JWKS endpoint: keep the event loop free for other requests
            principal = await anyio.to_thread.run_sync(self._verifier.verify, token)
        except InvalidTokenError:
            return None
        return AccessToken(token=token, client_id=principal.client_id, scopes=sorted(principal.scopes))


def current_principal() -> Principal | None:
    """The authenticated caller of the current MCP request, if any."""
    access = get_access_token()
    if access is None:
        return None
    return Principal(access.client_id, frozenset(access.scopes))


def requires_scope(scope: str) -> Callable[[Callable[P, dict[str, Any]]], Callable[P, dict[str, Any]]]:
    """Decorator: run the tool only if the caller holds ``scope``; otherwise return a forbidden result."""

    def decorate(tool: Callable[P, dict[str, Any]]) -> Callable[P, dict[str, Any]]:
        @functools.wraps(tool)  # keeps the signature: the SDK builds the tool's input schema from it
        def guarded(*args: P.args, **kwargs: P.kwargs) -> dict[str, Any]:
            principal = current_principal()
            try:
                if principal is None:
                    raise ForbiddenError(scope)
                authorize(principal, scope)
            except ForbiddenError as e:
                return {"error": str(e)}
            return tool(*args, **kwargs)

        return guarded

    return decorate
