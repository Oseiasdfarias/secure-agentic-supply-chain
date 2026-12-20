"""One contract for every TaskClaims: in-memory, fake Valkey (its Lua runs) and DynamoDB (moto) always,
real Valkey with RUN_INTEGRATION=1 (P16, ADR 0028).

A claim is a lease plus a fencing token: one owner at a time, the token rises with every new owner and never
goes back, and a write fenced by a token is refused once a newer owner exists."""

import os
import secrets
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from supplychain.orchestrator.adapters.memory_claims import InMemoryTaskClaims

ROOT = Path(__file__).resolve().parents[4]
INTEGRATION = os.environ.get("RUN_INTEGRATION") == "1"
LEASE = timedelta(seconds=120)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def env_value(key: str) -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    raise KeyError(key)


class Serialized:
    """moto applies conditional writes without a lock (measured in the gateway's ledger contract); DynamoDB
    serializes writes to one item, so the test does too."""

    def __init__(self, client) -> None:
        self._client = client
        self._lock = threading.Lock()

    def update_item(self, **kwargs):
        with self._lock:
            return self._client.update_item(**kwargs)

    def transact_write_items(self, **kwargs):
        with self._lock:
            return self._client.transact_write_items(**kwargs)

    def __getattr__(self, name: str):
        return getattr(self._client, name)


def fake_valkey(clock):
    import fakeredis

    from supplychain.orchestrator.adapters.valkey_claims import ValkeyTaskClaims

    return ValkeyTaskClaims(fakeredis.FakeRedis(), clock, prefix=f"claim:test-{secrets.token_hex(4)}")


def dynamodb(clock):
    import boto3
    from moto import mock_aws

    from supplychain.orchestrator.adapters.dynamo_claims import DynamoTaskClaims, create_table

    mock = mock_aws()
    mock.start()
    client = Serialized(boto3.client("dynamodb", region_name="us-east-1"))
    create_table(client)
    claims = DynamoTaskClaims(client, clock)
    claims._mock = mock
    return claims


def valkey(clock):
    import redis

    from supplychain.orchestrator.adapters.valkey_claims import ValkeyTaskClaims

    client = redis.Redis(
        host="127.0.0.1",
        port=6379,
        username="orchestrator",
        password=env_value("VALKEY_ORCHESTRATOR_PASSWORD"),
    )
    return ValkeyTaskClaims(client, clock, prefix=f"claim:test-{secrets.token_hex(4)}")


FACTORIES = [
    pytest.param(InMemoryTaskClaims, id="in-memory"),
    pytest.param(fake_valkey, id="fake-valkey"),
    pytest.param(dynamodb, id="dynamodb"),
]
if INTEGRATION:
    FACTORIES.append(pytest.param(valkey, id="valkey", marks=pytest.mark.integration))


@pytest.fixture(params=FACTORIES)
def store(request):
    clock = Clock()
    claims = request.param(clock)
    yield claims, clock
    mock = getattr(claims, "_mock", None)
    if mock is not None:
        mock.stop()


def test_one_owner_at_a_time(store):
    claims, _ = store
    barrier = threading.Barrier(8)
    got = []

    def go(i: int) -> None:
        barrier.wait()
        got.append(claims.claim("session:s1", f"worker-{i}", LEASE))

    threads = [threading.Thread(target=go, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    winners = [c for c in got if c is not None]
    assert len(winners) == 1
    assert claims.holds(winners[0])


def test_expired_claim_goes_to_the_next_owner_with_a_higher_token(store):
    claims, clock = store
    a = claims.claim("session:s1", "worker-a", LEASE)
    assert a is not None
    assert claims.claim("session:s1", "worker-b", LEASE) is None  # still held
    clock.now += LEASE + timedelta(seconds=1)
    b = claims.claim("session:s1", "worker-b", LEASE)
    assert b is not None
    assert b.token > a.token
    assert not claims.holds(a)
    assert claims.holds(b)


def test_renew_by_the_owner_keeps_the_token(store):
    claims, clock = store
    a = claims.claim("session:s1", "worker-a", LEASE)
    clock.now += timedelta(seconds=100)
    renewed = claims.renew(a, LEASE)
    assert renewed is not None
    assert renewed.token == a.token
    assert renewed.expires_at == clock.now + LEASE
    clock.now += timedelta(seconds=100)  # past the first lease, inside the renewed one
    assert claims.claim("session:s1", "worker-b", LEASE) is None
    assert claims.holds(renewed)


def test_a_lost_claim_cannot_be_renewed(store):
    claims, clock = store
    a = claims.claim("session:s1", "worker-a", LEASE)
    clock.now += LEASE + timedelta(seconds=1)
    assert claims.claim("session:s1", "worker-b", LEASE) is not None
    assert claims.renew(a, LEASE) is None


def test_stale_owner_cannot_mark_done(store):
    claims, clock = store
    a = claims.claim("session:s1", "worker-a", LEASE)
    clock.now += LEASE + timedelta(seconds=1)
    b = claims.claim("session:s1", "worker-b", LEASE)
    assert claims.done(a, {"job": "j1"}) is False
    assert claims.done(b, {"job": "j1"}) is True
    last = claims.last_done("session:s1")
    assert last is not None
    assert (last["owner"], last["token"], last["job"]) == ("worker-b", str(b.token), "j1")


def test_release_by_a_stranger_is_ignored(store):
    claims, clock = store
    a = claims.claim("session:s1", "worker-a", LEASE)
    clock.now += LEASE + timedelta(seconds=1)
    b = claims.claim("session:s1", "worker-b", LEASE)
    claims.release(a)  # a stale owner letting go of what is no longer theirs
    assert claims.holds(b)
    claims.release(b)
    assert not claims.holds(b)
    c = claims.claim("session:s1", "worker-c", LEASE)
    assert c is not None
    assert c.token > b.token  # the token never goes back, even after a release


def test_last_done_of_an_unknown_resource(store):
    claims, _ = store
    assert claims.last_done("session:nope") is None
