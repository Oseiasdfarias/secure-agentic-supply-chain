"""The specialist's own request budget (OWASP LLM10): tool calls and tokens per invocation.

One agent serves one A2A context and may be invoked more than once, so the meter restarts at every
invocation. The wall clock is the orchestrator's business: its A2A call has a timeout and its own budget.
"""

from __future__ import annotations

from typing import Any

from strands.hooks import (
    BeforeInvocationEvent,
    BeforeModelCallEvent,
    BeforeToolCallEvent,
    HookProvider,
    HookRegistry,
)

from supplychain.security.budget import BudgetMeter, RequestBudget

STOP_MESSAGE = "request budget exceeded"


class SpecialistBudget(HookProvider):
    def __init__(self, budget: RequestBudget) -> None:
        self._budget = budget
        self.meter = BudgetMeter(budget)

    def register_hooks(self, registry: HookRegistry, **_: Any) -> None:
        registry.add_callback(BeforeInvocationEvent, self._start)
        registry.add_callback(BeforeToolCallEvent, self._before_tool)
        registry.add_callback(BeforeModelCallEvent, self._before_model)

    def _start(self, event: BeforeInvocationEvent) -> None:
        self.meter = BudgetMeter(self._budget)

    def _before_tool(self, event: BeforeToolCallEvent) -> None:
        if self.meter.tool_call() is not None:
            event.cancel_tool = STOP_MESSAGE
            event.agent.cancel(message=STOP_MESSAGE)

    def _before_model(self, event: BeforeModelCallEvent) -> None:
        usage = event.agent.event_loop_metrics.accumulated_usage
        used = int(usage.get("inputTokens", 0)) + int(usage.get("outputTokens", 0))
        if self.meter.model_call(used, event.projected_input_tokens or 0) is not None:
            event.cancel = STOP_MESSAGE
