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


def _only_text(result: Result) -> bool:
    """Only text content can be inspected; images or embedded resources are refused, not passed through."""
    content = result.get("content", [])
    return isinstance(content, list) and all(isinstance(i, dict) and i.get("type") == "text" for i in content)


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
            resolved, echoes = await anyio.to_thread.run_sync(
                self._pseudonymizer.resolve_value_with_map, arguments, actor
            )
            result = await call_next(replace(ctx, params={**ctx.params, "arguments": resolved}))
            if not isinstance(result, dict) or not _only_text(result):
                return _text_result({"error": "unsupported tool result"}, is_error=True)  # fail closed
            if result.get("isError"):
                # SDK validation errors can quote the received value: never send them back as they are
                return _text_result({"error": f"invalid arguments for {tool}"}, is_error=True)
            return await anyio.to_thread.run_sync(self._pseudonymize_result, result, actor, echoes)
        except Exception as e:  # vault/detector failure: fail closed, never pass raw data through
            logger.error("pii boundary failed for %s: %s", tool, type(e).__name__)
            return _text_result({"error": "security layer unavailable"}, is_error=True)

    def _pseudonymize_result(self, result: Result, actor: str, echoes: dict[str, str]) -> Result:
        content = [self._pseudonymize_item(item, actor, echoes) for item in result.get("content", [])]
        clean = {k: v for k, v in result.items() if k != "structuredContent"}  # raw copy of the data: drop it
        return {**clean, "content": content}

    def _pseudonymize_item(self, item: Any, actor: str, echoes: dict[str, str]) -> Any:
        # 1) exact echoes of values resolved for this call get their tokens back; 2) NER as a safety net
        text = self._pseudonymizer.retokenize_echoes(item["text"], echoes)
        return {**item, "text": self._pseudonymizer.pseudonymize(text, actor).text}
