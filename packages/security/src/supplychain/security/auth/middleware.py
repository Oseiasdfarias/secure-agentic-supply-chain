"""Inbound authentication: a bearer JWT is required on protected paths (pure ASGI middleware).

On success the verified ``Principal`` and ``Credentials`` are stored in the request state for the
handler; otherwise the request stops here with 401 (no/invalid token) or 403 (no READ scope).
The token is never logged.
"""

from __future__ import annotations

import json

import anyio
from starlette.types import ASGIApp, Receive, Scope, Send

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import READ, Credentials
from supplychain.security.auth.ports import TokenVerifier


def bearer_token(header: str) -> str | None:
    """The token of an ``Authorization: Bearer <token>`` header (scheme is case-insensitive), else None."""
    parts = header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":  # noqa: PLR2004 - scheme + token
        return None
    return parts[1]


class BearerAuthMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        verifier: TokenVerifier,
        protected_paths: tuple[str, ...] | None = ("/invocations",),
        public_paths: tuple[str, ...] = (),
    ):
        """``protected_paths=None`` protects every path except ``public_paths`` (an A2A server: the agent
        card and the health check are public, every JSON-RPC call needs a token)."""
        self._app = app
        self._verifier = verifier
        self._protected = protected_paths
        self._public = public_paths

    def _is_protected(self, path: str) -> bool:
        if self._protected is None:
            return path not in self._public
        return path in self._protected

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            # No WebSocket route is authenticated (yet): refuse them all instead of passing them through.
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http" or not self._is_protected(scope["path"]):
            await self._app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        token = bearer_token(headers.get("authorization", ""))
        try:
            if token is None:
                raise InvalidTokenError
            # verify() may wait on the JWKS endpoint: keep the event loop free for other requests
            principal = await anyio.to_thread.run_sync(self._verifier.verify, token)
        except InvalidTokenError:
            await _reply(send, 401, {"error": "unauthorized"}, www_authenticate=True)
            return
        if not principal.has(READ):
            await _reply(send, 403, {"error": "forbidden"})
            return
        scope.setdefault("state", {})
        scope["state"]["principal"] = principal
        scope["state"]["credentials"] = Credentials(token)
        await self._app(scope, receive, send)


async def _reply(send: Send, status: int, body: dict[str, str], www_authenticate: bool = False) -> None:
    payload = json.dumps(body).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]
    if www_authenticate:
        headers.append((b"www-authenticate", b'Bearer realm="supplychain"'))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": payload})
