"""Strands hooks that enforce a RequestBudget on one agent invocation (OWASP LLM10).

Before each tool call and each model call the meter is asked; over budget, the tool or model call is
cancelled and the loop is told to stop. A timer cancels the invocation when the wall-clock budget runs out
during a long model call; Strands stops at its next safe point (between streamed chunks or before a tool),
and the model client's own request timeout is the hard stop behind it.
"""

from __future__ import annotations

import threading
from typing import Any

from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent, HookProvider, HookRegistry

from supplychain.security.budget import BudgetMeter

STOP_MESSAGE = "request budget exceeded"


class BudgetHooks(HookProvider):
    def __init__(self, meter: BudgetMeter) -> None:
        self.meter = meter

    def register_hooks(self, registry: HookRegistry, **_: Any) -> None:
        registry.add_callback(BeforeToolCallEvent, self._before_tool)
        registry.add_callback(BeforeModelCallEvent, self._before_model)

    def _before_tool(self, event: BeforeToolCallEvent) -> None:
        if self.meter.tool_call() is not None:
            event.cancel_tool = STOP_MESSAGE
            event.agent.cancel(message=STOP_MESSAGE)

    def _before_model(self, event: BeforeModelCallEvent) -> None:
        usage = event.agent.event_loop_metrics.accumulated_usage
        used = int(usage.get("inputTokens", 0)) + int(usage.get("outputTokens", 0))
        if self.meter.model_call(used, event.projected_input_tokens or 0) is not None:
            event.cancel = STOP_MESSAGE


class WallClock:
    """Cancels the agent when the time budget runs out; ``fired`` tells the adapter why the loop stopped."""

    def __init__(self, agent: Any, meter: BudgetMeter) -> None:
        self.fired = False
        self._agent = agent
        self._timer = threading.Timer(meter.remaining_seconds(), self._fire)
        self._timer.daemon = True

    def _fire(self) -> None:
        self.fired = True
        self._agent.cancel(message=STOP_MESSAGE)

    def __enter__(self) -> WallClock:
        self._timer.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._timer.cancel()
