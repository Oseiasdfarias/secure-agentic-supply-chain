from types import SimpleNamespace

from supplychain.kb_specialist.adapters.budget_hooks import STOP_MESSAGE, SpecialistBudget
from supplychain.security.budget import RequestBudget


class FakeAgent:
    def __init__(self) -> None:
        self.cancelled: list[str | None] = []
        self.event_loop_metrics = SimpleNamespace(accumulated_usage={"inputTokens": 0, "outputTokens": 0})

    def cancel(self, message: str | None = None) -> None:
        self.cancelled.append(message)


def test_the_budget_restarts_at_every_invocation() -> None:
    hooks = SpecialistBudget(RequestBudget(max_tool_calls=1))
    agent = FakeAgent()
    hooks._before_tool(SimpleNamespace(agent=agent, cancel_tool=False))  # type: ignore[arg-type]
    over = SimpleNamespace(agent=agent, cancel_tool=False)
    hooks._before_tool(over)  # type: ignore[arg-type]
    assert over.cancel_tool == STOP_MESSAGE
    hooks._start(SimpleNamespace())  # type: ignore[arg-type]
    fresh = SimpleNamespace(agent=agent, cancel_tool=False)
    hooks._before_tool(fresh)  # type: ignore[arg-type]
    assert fresh.cancel_tool is False


def test_the_specialist_is_built_with_a_budget() -> None:
    from strands.models import Model

    from supplychain.kb_specialist.adapters.strands_specialist import make_specialist

    class Idle(Model):
        def update_config(self, **_: object) -> None: ...
        def get_config(self) -> dict[str, object]:
            return {}

        def structured_output(self, *a: object, **k: object) -> object:
            raise NotImplementedError

        async def stream(self, *a: object, **k: object):  # type: ignore[override]
            yield {}

    from strands.hooks import BeforeToolCallEvent

    agent = make_specialist(Idle(), search=None)  # type: ignore[arg-type]
    entries = agent.hooks._registered_callbacks.get(BeforeToolCallEvent, [])
    owners = {getattr(getattr(e, "callback", e), "__self__", None).__class__ for e in entries}
    assert SpecialistBudget in owners
