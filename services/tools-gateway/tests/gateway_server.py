"""Test helpers: run the real gateway app (with a fake token verifier) and call it over MCP/HTTP."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from supplychain.security.auth.errors import InvalidTokenError
from supplychain.security.auth.model import READ, WRITE, Principal
from supplychain.security.pii.policy import DataPolicy
from supplychain.security.pii.service import Pseudonymizer
from supplychain.security.pii.vaults import InMemoryVault

DATA = Path(__file__).resolve().parents[3] / "data" / "generated"
PRINCIPALS = {
    "analyst-token": Principal("analyst-client", frozenset({READ})),
    "supervisor-token": Principal("supervisor-client", frozenset({READ, WRITE})),
    "no-scope-token": Principal("analyst-client", frozenset()),
}


class FakeTokenVerifier:
    def verify(self, token: str) -> Principal:
        if token not in PRINCIPALS:
            raise InvalidTokenError
        return PRINCIPALS[token]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def running(app: Any) -> Iterator[str]:
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


async def call(
    base_url: str, token: str, tool: str, args: dict[str, Any], extra_headers: dict[str, str] | None = None
) -> str:
    headers = {"Authorization": f"Bearer {token}"} | (extra_headers or {})
    async with (
        create_mcp_http_client(headers=headers) as http,
        streamable_http_client(f"{base_url}/mcp", http_client=http) as streams,
        ClientSession(streams[0], streams[1]) as session,
    ):
        await session.initialize()
        result = await session.call_tool(tool, args)
        return " ".join(getattr(c, "text", "") for c in result.content)


class NoPiiDetector:
    """For tests about auth or tools, not about PII: detects nothing."""

    def detect(self, text: str) -> list:
        return []


def passthrough_pseudonymizer() -> Pseudonymizer:
    return Pseudonymizer(NoPiiDetector(), InMemoryVault(), DataPolicy())
