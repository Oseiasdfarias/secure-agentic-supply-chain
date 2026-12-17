import time
from types import SimpleNamespace

from supplychain.orchestrator.adapters.budget_hooks import STOP_MESSAGE, BudgetHooks, WallClock
from supplychain.security.budget import BudgetMeter, RequestBudget


class FakeAgent:
    def __init__(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        self.cancelled: list[str | None] = []
        usage = {"inputTokens": input_tokens, "outputTokens": output_tokens}
        self.event_loop_metrics = SimpleNamespace(accumulated_usage=usage)

    def cancel(self, message: str | None = None) -> None:
        self.cancelled.append(message)


def test_a_model_call_over_the_token_budget_is_cancelled() -> None:
    hooks = BudgetHooks(BudgetMeter(RequestBudget(max_tokens=5000)))
    event = SimpleNamespace(agent=FakeAgent(3000, 200), projected_input_tokens=3872, cancel=False)
    hooks._before_model(event)  # type: ignore[arg-type]
    assert event.cancel == STOP_MESSAGE
    assert hooks.meter.exceeded == "tokens"


def test_a_model_call_within_budget_goes_ahead() -> None:
    hooks = BudgetHooks(BudgetMeter(RequestBudget(max_tokens=5000)))
    event = SimpleNamespace(agent=FakeAgent(1000, 50), projected_input_tokens=None, cancel=False)
    hooks._before_model(event)  # type: ignore[arg-type]
    assert event.cancel is False
    assert hooks.meter.exceeded is None


def test_a_tool_call_over_budget_is_cancelled_and_the_loop_told_to_stop() -> None:
    hooks = BudgetHooks(BudgetMeter(RequestBudget(max_tool_calls=1)))
    agent = FakeAgent()
    first = SimpleNamespace(agent=agent, cancel_tool=False)
    second = SimpleNamespace(agent=agent, cancel_tool=False)
    hooks._before_tool(first)  # type: ignore[arg-type]
    hooks._before_tool(second)  # type: ignore[arg-type]
    assert first.cancel_tool is False
    assert second.cancel_tool == STOP_MESSAGE
    assert agent.cancelled == [STOP_MESSAGE]


def test_the_wall_clock_cancels_a_long_call() -> None:
    agent = FakeAgent()
    with WallClock(agent, BudgetMeter(RequestBudget(max_seconds=0.05))) as clock:
        time.sleep(0.2)
    assert clock.fired
    assert agent.cancelled == [STOP_MESSAGE]


def test_the_wall_clock_is_disarmed_when_the_call_ends_in_time() -> None:
    agent = FakeAgent()
    with WallClock(agent, BudgetMeter(RequestBudget(max_seconds=5))) as clock:
        pass
    time.sleep(0.05)
    assert not clock.fired
    assert agent.cancelled == []
