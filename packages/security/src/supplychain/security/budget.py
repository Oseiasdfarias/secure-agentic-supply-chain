"""A per-request budget for the agent loop (OWASP LLM10, unbounded consumption): pure, no framework.

Three limits: tool calls, tokens (used so far plus what the next model call will send) and wall-clock
seconds. The meter is asked before each tool call and each model call; the first limit crossed is the reason,
and it stays the reason. The agent adapters turn a reason into a clean stop, never a half-finished action.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

DEFAULT_MAX_TOOL_CALLS = 8
DEFAULT_MAX_TOKENS = 12_000
DEFAULT_MAX_SECONDS = 300.0  # a CPU-only 3B model needs ~250 s for a 4k-token context; 30-60 s on GPU


@dataclass(frozen=True, slots=True)
class RequestBudget:
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS
    max_tokens: int = DEFAULT_MAX_TOKENS
    max_seconds: float = DEFAULT_MAX_SECONDS

    def __post_init__(self) -> None:
        if min(self.max_tool_calls, self.max_tokens, self.max_seconds) <= 0:
            raise ValueError("budget limits must be positive")


class BudgetMeter:
    def __init__(self, budget: RequestBudget, clock: Callable[[], float] = time.monotonic) -> None:
        self._budget = budget
        self._clock = clock
        self._started = clock()
        self._tool_calls = 0
        self.exceeded: str | None = None  # tool_calls | tokens | time

    def _over_time(self) -> bool:
        return self._clock() - self._started >= self._budget.max_seconds

    def _settle(self, reason: str | None) -> str | None:
        if self.exceeded is None and reason is not None:
            self.exceeded = reason
        return self.exceeded

    def remaining_seconds(self) -> float:
        return max(0.0, self._budget.max_seconds - (self._clock() - self._started))

    def tool_call(self) -> str | None:
        """Count one tool call; the reason to stop, if any."""
        self._tool_calls += 1
        if self._over_time():
            return self._settle("time")
        return self._settle("tool_calls" if self._tool_calls > self._budget.max_tool_calls else None)

    def model_call(self, used_tokens: int, projected_input: int) -> str | None:
        """Before a model call: tokens used so far plus the projected input of this call."""
        if self._over_time():
            return self._settle("time")
        over = used_tokens + projected_input > self._budget.max_tokens
        return self._settle("tokens" if over else None)
