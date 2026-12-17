import pytest

from supplychain.security.budget import BudgetMeter, RequestBudget


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def meter(**limits: float) -> tuple[BudgetMeter, Clock]:
    clock = Clock()
    return BudgetMeter(RequestBudget(**limits), clock), clock  # type: ignore[arg-type]


def test_defaults_are_the_documented_limits() -> None:
    assert RequestBudget() == RequestBudget(max_tool_calls=8, max_tokens=12_000, max_seconds=300.0)


@pytest.mark.parametrize("bad", [{"max_tool_calls": 0}, {"max_tokens": -1}, {"max_seconds": 0}])
def test_limits_must_be_positive(bad: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="positive"):
        RequestBudget(**bad)  # type: ignore[arg-type]


def test_the_ninth_tool_call_exceeds_a_limit_of_eight() -> None:
    m, _ = meter(max_tool_calls=8)
    assert [m.tool_call() for _ in range(8)] == [None] * 8
    assert m.tool_call() == "tool_calls"
    assert m.exceeded == "tool_calls"


def test_tokens_count_what_was_used_plus_what_the_next_call_will_send() -> None:
    m, _ = meter(max_tokens=1000)
    assert m.model_call(used_tokens=0, projected_input=600) is None
    assert m.model_call(used_tokens=700, projected_input=400) == "tokens"


def test_wall_clock_is_checked_at_every_step() -> None:
    m, clock = meter(max_seconds=10)
    assert m.tool_call() is None
    clock.now += 10.5
    assert m.model_call(used_tokens=0, projected_input=0) == "time"
    assert m.remaining_seconds() == 0.0


def test_the_first_reason_sticks() -> None:
    m, clock = meter(max_tool_calls=1, max_seconds=10)
    m.tool_call()
    assert m.tool_call() == "tool_calls"
    clock.now += 20
    assert m.model_call(used_tokens=0, projected_input=0) == "tool_calls"
