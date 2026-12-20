"""P16: one owner per session across workers, and a result fenced by the owner's claim (ADR 0028)."""

import itertools
import threading
import time
from datetime import UTC, datetime, timedelta

from supplychain.orchestrator.adapters.memory_claims import InMemoryTaskClaims
from supplychain.orchestrator.adapters.memory_queue import InMemoryJobQueue, InMemoryResults
from supplychain.orchestrator.application.claims import SESSION_LEASE
from supplychain.orchestrator.application.jobs import Job, Worker


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def overlaps(spans: list[tuple[float, float]]) -> bool:
    spans = sorted(spans)
    return any(later[0] < earlier[1] for earlier, later in itertools.pairwise(spans))


def drain(workers, queue, rounds: int = 20) -> None:
    for _ in range(rounds):
        if queue.stored() == 0:
            return
        for name, w in workers:
            w.run_once(name, block_ms=0, reclaim_idle_ms=0)


def test_two_workers_never_run_one_session_at_once():
    clock = Clock()
    claims = InMemoryTaskClaims(clock)
    queue, results = InMemoryJobQueue(), InMemoryResults(claims)
    spans: list[tuple[float, float]] = []
    ran: list[str] = []
    lock = threading.Lock()

    def slow(job):
        start = time.monotonic()
        time.sleep(0.05)
        with lock:
            spans.append((start, time.monotonic()))
            ran.append(job.id)
        return {"result": job.id}

    a = Worker(queue, results, slow, claims=claims, owner="worker-a")
    b = Worker(queue, results, slow, claims=claims, owner="worker-b")
    queue.publish(Job("j1", "s1", {}))
    queue.publish(Job("j2", "s1", {}))
    first = [
        threading.Thread(target=w.run_once, args=(n,), kwargs={"block_ms": 0, "batch": 1})
        for n, w in (("a", a), ("b", b))
    ]
    for t in first:
        t.start()
    for t in first:
        t.join()
    drain([("a", a), ("b", b)], queue)
    assert sorted(ran) == ["j1", "j2"]  # each once
    assert not overlaps(spans)
    assert claims.last_done("session:s1") is not None


def test_a_worker_that_lost_its_lease_does_not_store_its_result(caplog):
    clock = Clock()
    claims = InMemoryTaskClaims(clock)
    queue, results = InMemoryJobQueue(), InMemoryResults(claims)

    def stalls(job):
        clock.now += SESSION_LEASE + timedelta(seconds=1)  # a long pause (GC, a stuck call)...
        assert claims.claim("session:s1", "worker-b", SESSION_LEASE) is not None  # ...and B takes over
        return {"result": "late"}

    w = Worker(queue, results, stalls, claims=claims, owner="worker-a")
    queue.publish(Job("j1", "s1", {}))
    with caplog.at_level("INFO"):
        assert w.run_once("a", block_ms=0) == 0
    assert results.get("j1") is None
    assert queue.unacked() == 1  # left for the session's new owner
    assert "job j1: lost session s1, result dropped" in caplog.text


def test_sessions_still_run_in_parallel():
    clock = Clock()
    claims = InMemoryTaskClaims(clock)
    queue, results = InMemoryJobQueue(), InMemoryResults(claims)
    both = threading.Barrier(2, timeout=2)  # breaks unless the two sessions run at the same time

    def meet(job):
        both.wait()
        return {"result": job.id}

    w = Worker(queue, results, meet, max_parallel=2, claims=claims, owner="worker-a")
    queue.publish(Job("j1", "s1", {}))
    queue.publish(Job("j2", "s2", {}))
    assert w.run_once("a", block_ms=0) == 2


def test_a_job_longer_than_the_lease_keeps_its_session():
    """The lease is renewed while the job runs, not only between jobs: a slow answer is not a lost one."""
    clock = Clock()
    claims = InMemoryTaskClaims(clock)
    queue, results = InMemoryJobQueue(), InMemoryResults(claims)
    lease = timedelta(seconds=0.3)

    def slow(job):
        for _ in range(6):  # 0.6 s of real time, twice the lease, while the clock follows it
            time.sleep(0.1)
            clock.now += timedelta(seconds=0.1)
        return {"result": "slow but mine"}

    w = Worker(queue, results, slow, claims=claims, owner="worker-a", lease=lease)
    queue.publish(Job("j1", "s1", {}))
    assert w.run_once("a", block_ms=0) == 1
    assert results.get("j1") == {"result": "slow but mine"}


def test_without_claims_the_worker_behaves_as_before():
    queue, results = InMemoryJobQueue(), InMemoryResults()
    w = Worker(queue, results, lambda job: {"result": "ok"})
    queue.publish(Job("j1", "s1", {}))
    assert w.run_once("c1", block_ms=0) == 1
    assert results.get("j1") == {"result": "ok"}


def test_a_session_held_elsewhere_is_run_on_the_next_poll_once_it_is_free():
    """Review finding: a job read by a worker that could not claim its session used to sit pending on that
    worker until the reclaim time (10 min) ran out, although the owner finished seconds later."""
    clock = Clock()
    claims = InMemoryTaskClaims(clock)
    queue, results = InMemoryJobQueue(), InMemoryResults(claims)
    held = claims.claim("session:s1", "worker-a", SESSION_LEASE)  # A is answering s1
    assert held is not None
    b = Worker(queue, results, lambda job: {"result": job.id}, claims=claims, owner="worker-b")
    queue.publish(Job("j2", "s1", {}))

    assert b.run_once("b", block_ms=0) == 0  # held by A: handed back, not run
    claims.release(held)  # A finishes
    assert b.run_once("b", block_ms=0) == 1  # production reclaim idle (600 s), and still taken at once
    assert results.get("j2") == {"result": "j2"}
