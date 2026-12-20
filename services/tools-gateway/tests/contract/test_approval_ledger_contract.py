"""One contract for every ApprovalLedger: in-memory and fake Valkey (its Lua runs) always, real Valkey
with RUN_INTEGRATION=1 (make up).

The decision and the order it causes are one atomic step (P15, ADR 0027): there is no state in which a
record says approved and no order exists, or an order exists for a record still pending."""

import dataclasses
import os
import secrets
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from supplychain.domain.approval import ApprovalRecord, Decision, PendingAction, Status
from supplychain.domain.catalog import Sku
from supplychain.domain.procurement import ReorderRequest
from supplychain.tools_gateway.adapters.memory import InMemoryApprovalLedger

ROOT = Path(__file__).resolve().parents[4]
INTEGRATION = os.environ.get("RUN_INTEGRATION") == "1"
EVIDENCE = {"stock": 3, "reorder_point": 10, "supplier_id": "SUP-001"}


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


def in_memory(clock: Clock):
    ledger = InMemoryApprovalLedger(clock)

    def tamper(approval_id: str, payload: dict[str, str | int]) -> None:
        record = ledger._records[approval_id]  # a test reaching into the store: what an attacker would do
        action = dataclasses.replace(record.action, payload=payload)
        ledger._records[approval_id] = dataclasses.replace(record, action=action)

    return ledger, tamper


def _valkey_ledger(client, clock: Clock):
    import json

    from supplychain.tools_gateway.adapters.valkey_ledger import ValkeyApprovalLedger

    prefix = f"approval:test-{secrets.token_hex(4)}"
    ledger = ValkeyApprovalLedger(client, clock, prefix=prefix)

    def tamper(approval_id: str, payload: dict[str, str | int]) -> None:
        key = f"{prefix}:{approval_id}"
        row = json.loads(client.get(key))
        row["payload"] = payload
        client.set(key, json.dumps(row), keepttl=True)

    return ledger, tamper


def fake_valkey(clock: Clock):
    import fakeredis

    return _valkey_ledger(fakeredis.FakeRedis(), clock)


class Serialized:
    """moto checks a transaction's conditions and applies it without a lock: 8 threads can both pass (11 of 40
    runs, measured). DynamoDB itself serializes conditional writes to one item, so the test does too."""

    def __init__(self, client) -> None:
        self._client = client
        self._lock = threading.Lock()

    def transact_write_items(self, **kwargs):
        with self._lock:
            return self._client.transact_write_items(**kwargs)

    def __getattr__(self, name: str):
        return getattr(self._client, name)


def dynamodb(clock: Clock):
    import json

    import boto3
    from moto import mock_aws

    from supplychain.tools_gateway.adapters.dynamo_ledger import DynamoApprovalLedger, create_tables

    mock = mock_aws()
    mock.start()
    client = Serialized(boto3.client("dynamodb", region_name="us-east-1"))
    create_tables(client)
    ledger = DynamoApprovalLedger(client, clock)
    ledger._mock = mock  # stopped by the fixture

    def tamper(approval_id: str, payload: dict[str, str | int]) -> None:
        client.update_item(
            TableName="approvals",
            Key={"approval_id": {"S": approval_id}},
            UpdateExpression="SET payload = :p",
            ExpressionAttributeValues={":p": {"S": json.dumps(payload, sort_keys=True)}},
        )

    return ledger, tamper


def valkey(clock: Clock):
    import redis

    client = redis.Redis(
        host="127.0.0.1", port=6379, username="gateway", password=env_value("VALKEY_GATEWAY_PASSWORD")
    )
    return _valkey_ledger(client, clock)


FACTORIES = [
    pytest.param(in_memory, id="in-memory"),
    pytest.param(fake_valkey, id="fake-valkey"),
    pytest.param(dynamodb, id="dynamodb"),
]
if INTEGRATION:
    FACTORIES.append(pytest.param(valkey, id="valkey", marks=pytest.mark.integration))


@pytest.fixture(params=FACTORIES)
def store(request):
    clock = Clock()
    ledger, tamper = request.param(clock)
    yield ledger, clock, tamper
    mock = getattr(ledger, "_mock", None)
    if mock is not None:
        mock.stop()


def record(clock: Clock, hours: int = 24) -> ApprovalRecord:
    action = PendingAction(
        secrets.token_urlsafe(16),
        "reorder",
        {"sku": "SKU-0001", "qty": 7},
        "supervisor-client",
        clock.now,
        clock.now + timedelta(hours=hours),
    )
    return ApprovalRecord.requested(action, EVIDENCE)


def order_for(r: ApprovalRecord, at: datetime, by: str = "sergio.supervisor") -> ReorderRequest:
    return ReorderRequest(Sku("SKU-0001"), 7, r.action.requested_by, at, r.action.id, by)


def test_round_trip(store):
    ledger, _, _ = store
    r = record(store[1])
    ledger.request(r)
    assert ledger.get(r.action.id) == r
    assert [p.action.id for p in ledger.pending()] == [r.action.id]
    assert dict(ledger.get(r.action.id).evidence) == EVIDENCE


def test_unknown(store):
    ledger, clock, _ = store
    assert ledger.get("nope") is None
    assert ledger.decide("nope", Decision.APPROVE, "x", clock.now, None) is False
    assert ledger.orders() == []


def test_decide_and_order_are_stored_together(store):
    ledger, clock, _ = store
    r = record(clock)
    ledger.request(r)
    at = clock.now + timedelta(minutes=5)
    assert ledger.decide(r.action.id, Decision.APPROVE, "sergio.supervisor", at, order_for(r, at)) is True
    got = ledger.get(r.action.id)
    assert got is not None
    assert got.status is Status.APPROVED
    assert (got.decided_by, got.decided_at, got.executed_at) == ("sergio.supervisor", at, at)
    [order] = ledger.orders()
    assert (order.approval_id, order.approved_by) == (r.action.id, "sergio.supervisor")
    assert ledger.pending() == []


def test_reject_stores_no_order(store):
    ledger, clock, _ = store
    r = record(clock)
    ledger.request(r)
    assert ledger.decide(r.action.id, Decision.REJECT, "sergio.supervisor", clock.now, None) is True
    got = ledger.get(r.action.id)
    assert got is not None
    assert (got.status, got.executed_at) == (Status.REJECTED, None)
    assert ledger.orders() == []


def test_a_decided_record_cannot_be_decided_again(store):
    ledger, clock, _ = store
    r = record(clock)
    ledger.request(r)
    assert ledger.decide(r.action.id, Decision.REJECT, "sergio.supervisor", clock.now, None) is True
    at = clock.now
    assert ledger.decide(r.action.id, Decision.APPROVE, "sergio.supervisor", at, order_for(r, at)) is False
    assert ledger.get(r.action.id).status is Status.REJECTED
    assert ledger.orders() == []


def test_eight_threads_one_decision(store):
    ledger, clock, _ = store
    r = record(clock)
    ledger.request(r)
    barrier = threading.Barrier(8)
    wins: list[bool] = []

    def go() -> None:
        barrier.wait()
        at = clock.now
        wins.append(ledger.decide(r.action.id, Decision.APPROVE, "sergio.supervisor", at, order_for(r, at)))

    threads = [threading.Thread(target=go) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(wins) == [False] * 7 + [True]
    assert len(ledger.orders()) == 1


def test_expired_action_cannot_be_decided(store):
    ledger, clock, _ = store
    r = record(clock)
    ledger.request(r)
    clock.now += timedelta(hours=24)
    assert ledger.get(r.action.id) is None
    assert ledger.pending() == []
    at = clock.now
    assert ledger.decide(r.action.id, Decision.APPROVE, "x", at, order_for(r, at)) is False
    assert ledger.orders() == []


def test_tampered_record_is_refused(store):
    ledger, clock, tamper = store
    r = record(clock)
    ledger.request(r)
    tamper(r.action.id, {"sku": "SKU-0001", "qty": 9000})
    got = ledger.get(r.action.id)
    assert got is not None
    assert not got.intact()
    at = clock.now
    assert ledger.decide(r.action.id, Decision.APPROVE, "sergio.supervisor", at, order_for(r, at)) is False
    assert ledger.orders() == []
    assert ledger.get(r.action.id).status is Status.PENDING


def test_decided_record_outlives_the_action(store):
    ledger, clock, _ = store
    r = record(clock)
    ledger.request(r)
    at = clock.now
    assert ledger.decide(r.action.id, Decision.APPROVE, "sergio.supervisor", at, order_for(r, at)) is True
    clock.now += timedelta(hours=25)
    got = ledger.get(r.action.id)
    assert got is not None
    assert got.status is Status.APPROVED
    clock.now = at + timedelta(days=366)
    assert ledger.get(r.action.id) is None


def test_transaction_is_all_or_nothing(store):
    """An order already stored under this id makes the order write fail: the decision must not stay."""
    ledger, clock, _ = store
    if not hasattr(ledger, "_mock"):
        pytest.skip("DynamoDB only: it is the one ledger whose two writes go to two tables")
    r = record(clock)
    ledger.request(r)
    at = clock.now
    ledger._client.put_item(
        TableName="reorder_requests", Item={"approval_id": {"S": r.action.id}, "sku": {"S": "SKU-0001"}}
    )
    assert ledger.decide(r.action.id, Decision.APPROVE, "sergio.supervisor", at, order_for(r, at)) is False
    assert ledger.get(r.action.id).status is Status.PENDING
