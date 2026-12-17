"""A Strands hook that tells a streaming caller which tool the agent is about to call (P07).

Only the tool's name: its arguments are model output and can carry pseudonyms or injected text, which the
output guardrail has not seen yet.
"""

from __future__ import annotations

from typing import Any

from strands.hooks import BeforeToolCallEvent, HookProvider, HookRegistry

from supplychain.orchestrator.application.progress import emit


class ProgressHooks(HookProvider):
    def register_hooks(self, registry: HookRegistry, **_: Any) -> None:
        registry.add_callback(BeforeToolCallEvent, self._before_tool)

    def _before_tool(self, event: BeforeToolCallEvent) -> None:
        if getattr(event, "cancel_tool", False):  # the budget cancelled it (BudgetHooks runs first)
            return
        emit("tool_call", {"name": str(event.tool_use.get("name", "?"))})
