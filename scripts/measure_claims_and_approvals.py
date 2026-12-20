"""Measure P15 and P16 (ADR 0027, 0028) against the flows they replace. No network, no Docker.

usage: uv run python scripts/measure_claims_and_approvals.py [--rounds 1000] [--threads 8] [--crashes 500]
       [--stale 200] [--out docs/research/2026-12-claims-approvals.md]

Three questions, each asked of the old way ("before") and of every adapter ("after"):
1. Claims: T threads try to take one session at once, R times. Before: read the owner, set it if empty (what
   two workers do without a claim). How many rounds end with more than one owner?
2. CrashError between decision and order: before, the ADR 0018 flow (set the decision, then write the order)
   crashing between the two; after, ``ledger.decide`` with the order write failing inside the step. How many
   records say approved with no order?
3. A worker that stalled past its lease writes its result late, after another owner took the session. Before:
   a plain put. After: a put fenced by the claim's token. How many late writes are accepted?

DynamoDB runs on moto with its writes serialized per table, as the service serializes writes to one item
(moto alone does not: see the ledger contract)."""

from __future__ import annotations

import argparse
import secrets
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import boto3
import fakeredis
from moto import mock_aws

from supplychain.domain.approval import ApprovalRecord, Decision, PendingAction, Status
from supplychain.domain.catalog import Sku
from supplychain.domain.procurement import ReorderRequest
from supplychain.orchestrator.adapters.dynamo_claims import DynamoTaskClaims, create_table
from supplychain.orchestrator.adapters.memory_claims import InMemoryTaskClaims
from supplychain.orchestrator.adapters.memory_queue import InMemoryResults
from supplychain.orchestrator.adapters.valkey_claims import ValkeyTaskClaims
from supplychain.orchestrator.adapters.valkey_queue import ValkeyResults
from supplychain.tools_gateway.adapters.dynamo_ledger import DynamoApprovalLedger, create_tables
from supplychain.tools_gateway.adapters.memory import InMemoryApprovalLedger
from supplychain.tools_gateway.adapters.valkey_ledger import ValkeyApprovalLedger

LEASE = timedelta(seconds=120)
ADAPTERS = ("in-memory", "fake-valkey", "dynamodb")


@dataclass
class Row:
    what: str
    before: int
    after: dict[str, int] = field(default_factory=dict)
    out_of: int = 0


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


class Serialized:
    def __init__(self, client: Any) -> None:
        self._client = client
        self._lock = threading.Lock()

    def update_item(self, **kwargs: Any) -> Any:
        with self._lock:
            return self._client.update_item(**kwargs)

    def transact_write_items(self, **kwargs: Any) -> Any:
        with self._lock:
            return self._client.transact_write_items(**kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


@contextmanager
def dynamodb() -> Iterator[Any]:
    with mock_aws():
        yield Serialized(boto3.client("dynamodb", region_name="us-east-1"))


def race(threads: int, attempt: Callable[[int], bool]) -> int:
    """Run ``attempt`` in ``threads`` threads released together; return how many succeeded."""
    barrier = threading.Barrier(threads)
    wins: list[bool] = []

    def go(i: int) -> None:
        barrier.wait()
        wins.append(attempt(i))

    pool = [threading.Thread(target=go, args=(i,)) for i in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    return sum(wins)


# 1. claims ----------------------------------------------------------------------------------------------
def claims_before(rounds: int, threads: int) -> int:
    owners: dict[str, str] = {}
    doubled = 0
    for r in range(rounds):
        resource = f"session:{r}"

        def naive(i: int, resource: str = resource) -> bool:
            if owners.get(resource):
                return False
            threading.Event().wait(0.0005)  # the gap between the read and the write
            owners[resource] = f"worker-{i}"
            return True

        doubled += race(threads, naive) > 1
    return doubled


def claims_after(adapter: str, rounds: int, threads: int) -> int:
    clock = Clock()
    with _claims(adapter, clock) as claims:
        doubled = 0
        for r in range(rounds):

            def take(i: int, r: int = r) -> bool:
                return claims.claim(f"session:{r}", f"worker-{i}", LEASE) is not None

            doubled += race(threads, take) > 1
        return doubled


@contextmanager
def _claims(adapter: str, clock: Clock) -> Iterator[Any]:
    if adapter == "in-memory":
        yield InMemoryTaskClaims(clock)
    elif adapter == "fake-valkey":
        yield ValkeyTaskClaims(fakeredis.FakeRedis(), clock)
    else:
        with dynamodb() as client:
            create_table(client)
            yield DynamoTaskClaims(client, clock)


# 2. crash between decision and order ---------------------------------------------------------------------
class CrashError(Exception):
    pass


def crashes_before(crashes: int) -> int:
    """ADR 0018: SET NX the decision, then write the order; the process dies in between (no undecide)."""
    decisions: dict[str, str] = {}
    orders: dict[str, ReorderRequest] = {}
    for n in range(crashes):
        approval_id = f"a{n}"
        decisions.setdefault(approval_id, "approve")  # the decision is stored...
        with suppress(CrashError):
            raise CrashError  # ...and the process dies before the order write
    return sum(1 for a in decisions if a not in orders)


def crashes_after(adapter: str, crashes: int) -> int:
    clock = Clock()
    with _ledger(adapter, clock) as ledger:
        stranded = 0
        for _ in range(crashes):
            record = _record(clock)
            ledger.request(record)
            order = ReorderRequest(Sku("SKU-0001"), 7, "agent", clock.now, record.action.id, "sergio")
            with suppress(CrashError):
                ledger.decide(record.action.id, Decision.APPROVE, "sergio", clock.now, order)
            after = ledger.get(record.action.id)
            has_order = any(o.approval_id == record.action.id for o in ledger.orders())
            stranded += after is not None and after.status is Status.APPROVED and not has_order
        return stranded


@contextmanager
def _ledger(adapter: str, clock: Clock) -> Iterator[Any]:
    """A ledger whose order write crashes, the way each adapter can fail inside its one step."""
    if adapter == "in-memory":

        class Crashing(InMemoryApprovalLedger):
            def _store_order(self, order: ReorderRequest) -> None:
                raise CrashError

        yield Crashing(clock)
    elif adapter == "fake-valkey":
        ledger = ValkeyApprovalLedger(fakeredis.FakeRedis(), clock)

        def dies(**_: Any) -> Any:
            raise CrashError  # the connection drops before the script runs: Valkey ran nothing

        ledger._decide = dies  # type: ignore[assignment]
        yield ledger
    else:
        with dynamodb() as client:
            create_tables(client)

            class Dropping(Serialized):
                def transact_write_items(self, **kwargs: Any) -> Any:
                    raise CrashError  # the request never reaches DynamoDB: nothing of the transaction applies

            yield DynamoApprovalLedger(Dropping(client._client), clock)


def _record(clock: Clock) -> ApprovalRecord:
    action = PendingAction(
        secrets.token_urlsafe(12),
        "reorder",
        {"sku": "SKU-0001", "qty": 7},
        "agent",
        clock.now,
        clock.now + timedelta(hours=24),
    )
    return ApprovalRecord.requested(action, {"stock": 3, "reorder_point": 10, "supplier_id": "S001"})


# 3. a stalled worker's late write ------------------------------------------------------------------------
def stale_before(stale: int) -> int:
    results: dict[str, str] = {}
    for n in range(stale):
        results[f"j{n}"] = "from worker-b"
        results[f"j{n}"] = "from worker-a, late"  # nothing stops it
    return sum(v.endswith("late") for v in results.values())


def stale_after(adapter: str, stale: int) -> int:
    clock = Clock()
    accepted = 0
    with _fenced_store(adapter, clock) as (claims, put):
        for n in range(stale):
            resource = f"session:{n}"
            a = claims.claim(resource, "worker-a", LEASE)
            clock.now += LEASE + timedelta(seconds=1)
            b = claims.claim(resource, "worker-b", LEASE)
            assert b is not None
            accepted += put(a, f"j{n}")
    return accepted


@contextmanager
def _fenced_store(adapter: str, clock: Clock) -> Iterator[tuple[Any, Callable[[Any, str], bool]]]:
    with _claims(adapter, clock) as claims:
        if adapter == "in-memory":
            results = InMemoryResults(claims)
            yield claims, lambda c, job: results.put(job, {"result": "late"}, fence=c)
        elif adapter == "fake-valkey":
            store = ValkeyResults(claims._client, clock=clock)
            yield claims, lambda c, job: store.put(job, {"result": "late"}, fence=c)
        else:
            claims._client.create_table(
                TableName="results",
                KeySchema=[{"AttributeName": "job_id", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "job_id", "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
            )
            yield claims, lambda c, job: claims.put_fenced(c, "results", {"job_id": {"S": job}})


# report ----------------------------------------------------------------------------------------------------
def report(rounds: int, threads: int, crashes: int, stale: int) -> list[Row]:
    rows = [
        Row("two owners in one round", claims_before(rounds, threads), out_of=rounds),
        Row("approved but not executed after a crash", crashes_before(crashes), out_of=crashes),
        Row("late writes accepted from a lapsed owner", stale_before(stale), out_of=stale),
    ]
    for adapter in ADAPTERS:
        rows[0].after[adapter] = claims_after(adapter, rounds, threads)
        rows[1].after[adapter] = crashes_after(adapter, crashes)
        rows[2].after[adapter] = stale_after(adapter, stale)
    return rows


def markdown(rows: list[Row], command: str) -> str:
    head = "| measured | out of | before | " + " | ".join(f"after: {a}" for a in ADAPTERS) + " |"
    sep = "|---|---:|---:|" + "---:|" * len(ADAPTERS)
    body = [
        f"| {r.what} | {r.out_of} | {r.before} | " + " | ".join(str(r.after[a]) for a in ADAPTERS) + " |"
        for r in rows
    ]
    return "\n".join([head, sep, *body, "", f"Generated by `{command}`."])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--rounds", type=int, default=1000)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--crashes", type=int, default=500)
    p.add_argument("--stale", type=int, default=200)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    command = (
        f"uv run python scripts/measure_claims_and_approvals.py --rounds {a.rounds} --threads {a.threads} "
        f"--crashes {a.crashes} --stale {a.stale}"
    )
    table = markdown(report(a.rounds, a.threads, a.crashes, a.stale), command)
    print(table)
    if a.out:
        a.out.write_text(table + "\n")


if __name__ == "__main__":
    main()
