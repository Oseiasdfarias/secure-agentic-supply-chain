"""Token verification must not block the event loop (a slow JWKS would freeze every request)."""

import time

import anyio
import pytest

from supplychain.security.auth.model import READ, Principal
from supplychain.tools_gateway.adapters.mcp_auth import McpTokenVerifier


class SlowVerifier:
    def verify(self, token: str) -> Principal:
        time.sleep(0.5)  # a JWKS fetch stalling
        return Principal("analyst-client", frozenset({READ}))


@pytest.mark.anyio
async def test_verify_token_runs_off_the_event_loop():
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        for _ in range(10):
            await anyio.sleep(0.05)
            ticks += 1

    async with anyio.create_task_group() as tg:
        tg.start_soon(ticker)
        assert await McpTokenVerifier(SlowVerifier()).verify_token("t") is not None
        ticks_during_verification = ticks
    assert ticks_during_verification >= 5  # the loop kept running while the verifier slept
