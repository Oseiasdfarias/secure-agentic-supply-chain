"""One contract for every JobQueue + Results: in-memory and fakeredis always; Valkey: RUN_INTEGRATION=1."""

import os
import secrets
import time
from pathlib import Path

import pytest

from supplychain.orchestrator.adapters.memory_queue import InMemoryJobQueue, InMemoryResults
from supplychain.orchestrator.application.jobs import Job, Worker

ROOT = Path(__file__).resolve().parents[4]
INTEGRATION = os.environ.get("RUN_INTEGRATION") == "1"


def env_value(key: str) -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    raise KeyError(key)


def valkey():
    import redis

    from supplychain.orchestrator.adapters.valkey_queue import ValkeyJobQueue, ValkeyResults

    client = redis.Redis(
        host="127.0.0.1",
        port=6379,
        username="orchestrator",
        password=env_value("VALKEY_ORCHESTRATOR_PASSWORD"),
    )
    run = secrets.token_hex(4)
    return ValkeyJobQueue(client, stream=f"queue:test-{run}"), ValkeyResults(
        client, prefix=f"result:test-{run}"
    )


def fake_valkey():
    """The Valkey adapters on fakeredis: the stream commands run on every check, without a server."""
    import fakeredis

    from supplychain.orchestrator.adapters.valkey_queue import ValkeyJobQueue, ValkeyResults

    client = fakeredis.FakeRedis()
    return ValkeyJobQueue(client), ValkeyResults(client)


FACTORIES = [
    pytest.param(lambda: (InMemoryJobQueue(), InMemoryResults()), id="in-memory"),
    pytest.param(fake_valkey, id="fake-valkey"),
]
if INTEGRATION:
    FACTORIES.append(pytest.param(valkey, id="valkey", marks=pytest.mark.integration))


@pytest.fixture(params=FACTORIES)
def backend(request):
    return request.param()


def test_published_jobs_arrive_once_in_order(backend):
    queue, _ = backend
    for i in range(3):
        queue.publish(Job(f"j{i}", "s", {"prompt": f"p{i}"}))
    first = queue.receive("c1", 10, 100)
    assert [d.job.id for d in first] == ["j0", "j1", "j2"]
    assert first[0].job.payload == {"prompt": "p0"}
    assert queue.receive("c2", 10, 100) == []  # each entry goes to one consumer


def test_unacknowledged_deliveries_can_be_reclaimed_and_acked_ones_cannot(backend):
    queue, _ = backend
    queue.publish(Job("j1", "s", {}))
    queue.publish(Job("j2", "s", {}))
    taken = queue.receive("dead-worker", 10, 100)
    queue.ack(taken[0])
    time.sleep(0.05)
    reclaimed = queue.reclaim("c2", 20, 10)
    assert [d.job.id for d in reclaimed] == ["j2"]


def test_failures_are_counted_per_job(backend):
    _, results = backend
    assert [results.failed("j1"), results.failed("j1"), results.failed("j2")] == [1, 2, 1]


def test_an_acknowledged_entry_is_deleted_so_its_token_does_not_linger(backend):
    queue, _ = backend
    queue.publish(Job("j1", "s", {"token": "secret"}))
    queue.ack(queue.receive("c1", 10, 100)[0])
    assert queue.stored() == 0


def test_results_round_trip(backend):
    _, results = backend
    assert results.get("nope") is None
    results.put("j1", {"result": "ok", "trace": [{"layer": "pii"}]})
    assert results.get("j1") == {"result": "ok", "trace": [{"layer": "pii"}]}


def test_the_worker_over_this_backend_runs_a_duplicate_once(backend):
    queue, results = backend
    calls: list[str] = []
    worker = Worker(queue, results, lambda job: calls.append(job.id) or {"result": "ok"})
    queue.publish(Job("dup", "s", {}))
    queue.publish(Job("dup", "s", {}))
    worker.run_once("c1", block_ms=100)
    worker.run_once("c1", block_ms=100)
    assert calls == ["dup"]


def test_touch_resets_the_idle_time_of_held_deliveries(backend):
    queue, _ = backend
    queue.publish(Job("j1", "s", {}))
    taken = queue.receive("c1", 10, 100)
    time.sleep(0.05)
    queue.touch("c1", taken)
    assert queue.reclaim("c2", 40, 10) == []  # still held: idle was reset


def test_a_released_delivery_is_taken_by_the_next_reclaim_at_once(backend):
    queue, _ = backend
    queue.publish(Job("j1", "s", {}))
    taken = queue.receive("c1", 10, 100)
    queue.release("c1", taken)
    again = queue.reclaim("c2", 600_000, 10)  # the production idle time: no waiting it out
    assert [d.job.id for d in again] == ["j1"]
