"""The MCP streamable-HTTP transport, with a note of every status the gateway answered (P06).

The MCP client reports a 503 and a 401 as the same ``MCPError(-32603)``, so the exception cannot tell a busy
gateway from a refused token. The statuses can: the session retry reads them to decide."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client


def recording_transport(
    url: str, headers: dict[str, str], statuses: list[int]
) -> Callable[[], AbstractAsyncContextManager[Any]]:
    """A ``transport_callable`` for Strands' MCPClient; appends the status of each POST to ``statuses``."""

    async def note(response: Any) -> None:
        if response.request.method == "POST":  # the GET event stream may answer 405 by design
            statuses.append(response.status_code)

    @asynccontextmanager
    async def transport() -> AsyncIterator[Any]:
        async with create_mcp_http_client(headers=headers) as http:
            http.event_hooks["response"].append(note)
            async with streamable_http_client(url=url, http_client=http) as streams:
                yield streams

    return transport
