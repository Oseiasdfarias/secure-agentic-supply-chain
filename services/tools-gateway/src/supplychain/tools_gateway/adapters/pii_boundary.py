"""The gateway's PII boundary: one MCP server middleware around every ``tools/call``.

In:  pseudonyms in the arguments (``<CPF_1>``) are resolved to real values for the caller (actor).
Out: personal data in the result is replaced with the caller's pseudonyms before it leaves.
Errors raised before the tool runs (argument validation) may echo the received value, so their text
is replaced with a fixed message. If the vault or the detector fails, the call fails closed.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import anyio

from supplychain.security.pii.service import Pseudonymizer

logger = logging.getLogger(__name__)

Result = dict[str, Any]


def _text_result(payload: dict[str, str], is_error: bool = False) -> Result:
    return {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": is_error}


class PiiBoundaryMiddleware:
    def __init__(self, pseudonymizer: Pseudonymizer, actor_of: Callable[[], str | None]) -> None:
        self._pseudonymizer = pseudonymizer
        self._actor_of = actor_of

    async def __call__(self, ctx: Any, call_next: Callable[[Any], Any]) -> Any:
        if ctx.method != "tools/call":
            return await call_next(ctx)
        tool = str((ctx.params or {}).get("name", "tool"))
        actor = self._actor_of()
        if actor is None:
            return _text_result({"error": "unauthenticated"}, is_error=True)
        try:
            arguments = (ctx.params or {}).get("arguments") or {}
            resolved = await anyio.to_thread.run_sync(self._pseudonymizer.resolve_value, arguments, actor)
            result = await call_next(replace(ctx, params={**ctx.params, "arguments": resolved}))
            if not isinstance(result, dict):
                return result
            if result.get("isError"):
                # SDK validation errors can quote the received value: never send them back as they are
                return _text_result({"error": f"invalid arguments for {tool}"}, is_error=True)
            return await anyio.to_thread.run_sync(self._pseudonymize_result, result, actor)
        except Exception as e:  # vault/detector failure: fail closed, never pass raw data through
            logger.error("pii boundary failed for %s: %s", tool, type(e).__name__)
            return _text_result({"error": "security layer unavailable"}, is_error=True)

    def _pseudonymize_result(self, result: Result, actor: str) -> Result:
        content = [self._pseudonymize_item(item, actor) for item in result.get("content", [])]
        clean = {k: v for k, v in result.items() if k != "structuredContent"}  # raw copy of the data: drop it
        return {**clean, "content": content}

    def _pseudonymize_item(self, item: Any, actor: str) -> Any:
        if isinstance(item, dict) and item.get("type") == "text":
            return {**item, "text": self._pseudonymizer.pseudonymize(item["text"], actor).text}
        return item
