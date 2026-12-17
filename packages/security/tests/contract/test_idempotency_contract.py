"""One contract for every IdempotencyStore: in-memory always, Valkey with RUN_INTEGRATION=1 (make up)."""

import secrets
import threading

import pytest
from contract.test_vault_contract import INTEGRATION, env_value

from supplychain.security.idempotency import InMemoryIdempotencyStore


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def valkey(clock: Clock):
    import redis

    from supplychain.security.idempotency import ValkeyIdempotencyStore

    client = redis.Redis(
        host="127.0.0.1", port=6379, username="gateway", password=env_value("VALKEY_GATEWAY_PASSWORD")
    )
    return ValkeyIdempotencyStore(client, ttl_seconds=60, prefix=f"idem:test-{secrets.token_hex(4)}")


FACTORIES = [pytest.param(lambda clock: InMemoryIdempotencyStore(60, clock), id="in-memory")]
if INTEGRATION:
    FACTORIES.append(pytest.param(valkey, id="valkey", marks=pytest.mark.integration))


@pytest.fixture(params=FACTORIES)
def store(request):
    clock = Clock()
    return request.param(clock), clock


def test_the_first_claim_wins_and_later_ones_see_its_value(store):
    s, _ = store
    assert s.claim("k", "first") is None
    assert s.claim("k", "second") == "first"
    assert s.claim("other", "x") is None


def test_concurrent_claims_have_one_winner(store):
    s, _ = store
    barrier = threading.Barrier(8)
    seen: list[str | None] = []

    def go(i: int) -> None:
        barrier.wait()
        seen.append(s.claim("race", f"v{i}"))

    threads = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    winners = [v for v in seen if v is None]
    assert len(winners) == 1
    assert len({v for v in seen if v is not None}) == 1  # everyone else sees the same winner


def test_a_claim_expires(store):
    s, clock = store
    if not isinstance(s, InMemoryIdempotencyStore):
        pytest.skip("Valkey expires by its own clock")
    s.claim("k", "first")
    clock.now += 61
    assert s.claim("k", "again") is None


def test_forget_releases_a_claim(store):
    s, _ = store
    s.claim("k", "first")
    s.forget("k")
    assert s.claim("k", "again") is None
