"""One contract for every PendingActions: in-memory always, Valkey with RUN_INTEGRATION=1 (make up)."""

import os
import secrets
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from supplychain.domain.approval import Decision, PendingAction
from supplychain.tools_gateway.adapters.memory import InMemoryPendingActions

ROOT = Path(__file__).resolve().parents[4]
INTEGRATION = os.environ.get("RUN_INTEGRATION") == "1"


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC).replace(microsecond=0)

    def __call__(self) -> datetime:
        return self.now


def env_value(key: str) -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    raise KeyError(key)


def valkey(clock: Clock):
    import redis

    from supplychain.tools_gateway.adapters.valkey_pending import ValkeyPendingActions

    client = redis.Redis(
        host="127.0.0.1", port=6379, username="gateway", password=env_value("VALKEY_GATEWAY_PASSWORD")
    )
    return ValkeyPendingActions(client, clock, prefix=f"approval:test-{secrets.token_hex(4)}")


FACTORIES = [pytest.param(InMemoryPendingActions, id="in-memory")]
if INTEGRATION:
    FACTORIES.append(pytest.param(valkey, id="valkey", marks=pytest.mark.integration))


@pytest.fixture(params=FACTORIES)
def store(request):
    clock = Clock()
    return request.param(clock), clock


def action(clock: Clock, hours: int = 24) -> PendingAction:
    return PendingAction(
        secrets.token_urlsafe(16),
        "reorder",
        {"sku": "SKU-0001", "qty": 7},
        "supervisor-client",
        clock.now,
        clock.now + timedelta(hours=hours),
    )


def test_round_trip(store):
    actions, clock = store
    a = action(clock)
    actions.add(a)
    assert actions.get(a.id) == a
    assert [p.id for p in actions.pending()] == [a.id]


def test_decide_once(store):
    actions, clock = store
    a = action(clock)
    actions.add(a)
    assert actions.decide(a.id, Decision.APPROVE, "sergio.supervisor") is True
    assert actions.decide(a.id, Decision.REJECT, "sergio.supervisor") is False
    assert actions.get(a.id) == a  # still found: deciding again is a conflict, not a 404
    assert actions.pending() == []


def test_unknown(store):
    actions, _ = store
    assert actions.get("nope") is None
    assert actions.decide("nope", Decision.APPROVE, "x") is False


def test_expired(store):
    actions, clock = store
    a = action(clock)
    actions.add(a)
    clock.now += timedelta(hours=24)
    assert actions.get(a.id) is None
    assert actions.pending() == []
    assert actions.decide(a.id, Decision.APPROVE, "x") is False


def test_concurrent_decisions_have_one_winner(store):
    actions, clock = store
    a = action(clock)
    actions.add(a)
    barrier = threading.Barrier(6)
    wins: list[bool] = []

    def go() -> None:
        barrier.wait()
        wins.append(actions.decide(a.id, Decision.APPROVE, "sergio.supervisor"))

    threads = [threading.Thread(target=go) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(wins) == [False] * 5 + [True]


def test_undecide_puts_the_action_back_for_a_human(store):
    actions, clock = store
    a = action(clock)
    actions.add(a)
    assert actions.decide(a.id, Decision.APPROVE, "sergio.supervisor") is True
    actions.undecide(a.id)
    assert [p.id for p in actions.pending()] == [a.id]
    assert actions.decide(a.id, Decision.APPROVE, "sergio.supervisor") is True
