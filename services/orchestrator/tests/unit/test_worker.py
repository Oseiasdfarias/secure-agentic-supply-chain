"""P12: the queue worker. At-least-once delivery, one execution per job, one message at a time per session."""

import threading
import time

from supplychain.orchestrator.adapters.memory_queue import InMemoryJobQueue, InMemoryResults
from supplychain.orchestrator.application.jobs import Job, Worker


def worker(handle, queue=None, results=None, parallel=4):
    queue = queue or InMemoryJobQueue()
    results = results or InMemoryResults()
    return Worker(queue, results, handle, max_parallel=parallel), queue, results


def test_a_job_runs_and_its_result_is_kept():
    w, queue, results = worker(lambda job: {"result": job.payload["prompt"].upper()})
    queue.publish(Job("j1", "s1", {"prompt": "hi"}))
    assert w.run_once("c1") == 1
    assert results.get("j1") == {"result": "HI"}
    assert queue.unacked() == 0


def test_the_same_job_delivered_twice_runs_once():
    calls: list[str] = []
    w, queue, _ = worker(lambda job: calls.append(job.id) or {"result": "ok"})
    queue.publish(Job("j1", "s1", {}))
    queue.publish(Job("j1", "s1", {}))  # a redelivery, or a publisher that retried
    w.run_once("c1")
    w.run_once("c1")
    assert calls == ["j1"]
    assert queue.unacked() == 0


def test_a_failed_job_is_not_acknowledged_and_runs_again():
    attempts: list[int] = []

    def flaky(job):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("model down")
        return {"result": "ok"}

    w, queue, results = worker(flaky)
    queue.publish(Job("j1", "s1", {}))
    w.run_once("c1")
    assert results.get("j1") is None
    assert queue.unacked() == 1  # left pending: another worker reclaims it
    w.run_once("c2", reclaim_idle_ms=0)
    assert results.get("j1") == {"result": "ok"}
    assert queue.unacked() == 0


def test_one_session_in_order_two_sessions_in_parallel():
    log: list[tuple[str, str, float]] = []
    lock = threading.Lock()

    def slow(job):
        with lock:
            log.append((job.session_id, "start:" + job.id, time.monotonic()))
        time.sleep(0.15)
        with lock:
            log.append((job.session_id, "end:" + job.id, time.monotonic()))
        return {"result": job.id}

    w, queue, _ = worker(slow)
    for job in [Job("a1", "A", {}), Job("b1", "B", {}), Job("a2", "A", {}), Job("b2", "B", {})]:
        queue.publish(job)
    started = time.monotonic()
    w.run_once("c1")
    elapsed = time.monotonic() - started

    def events(session):
        return [e for s, e, _ in log if s == session]

    assert events("A") == ["start:a1", "end:a1", "start:a2", "end:a2"]  # never overlapping, in order
    assert events("B") == ["start:b1", "end:b1", "start:b2", "end:b2"]
    assert elapsed < 0.55  # A and B ran side by side: about 0.3 s, not 0.6 s


def test_a_handler_result_error_is_still_a_result():
    w, queue, results = worker(lambda job: {"error": "sign in again"})
    queue.publish(Job("j1", "s1", {}))
    w.run_once("c1")
    assert results.get("j1") == {"error": "sign in again"}
    assert queue.unacked() == 0  # a refused job is done: retrying cannot fix it


def test_a_job_that_always_fails_is_given_up_and_its_session_moves_on():
    def poison(job):
        if job.id == "bad":
            raise RuntimeError("always fails")
        return {"result": job.id}

    w, queue, results = worker(poison)
    w = Worker(queue, results, poison, max_attempts=3)
    queue.publish(Job("bad", "s1", {}))
    queue.publish(Job("next", "s1", {}))
    w.run_once("c1")
    for _ in range(3):
        w.run_once("c1", reclaim_idle_ms=0)
    assert results.get("bad") == {"error": "could not answer; please ask again"}
    assert results.get("next") == {"result": "next"}  # the session is no longer blocked
    assert queue.unacked() == 0


def test_jobs_waiting_their_turn_in_a_session_are_not_reclaimed():
    """A session's later questions wait behind earlier ones; another worker must not take them meanwhile."""
    now = [0.0]
    queue = InMemoryJobQueue(clock=lambda: now[0])
    stolen: list[str] = []

    def slow(job):
        stolen.extend(d.job.id for d in queue.reclaim("other", 600_000, 16))
        now[0] += 250  # each answer takes 250 s, under the 300 s budget
        return {"result": "ok"}

    w, _, _ = worker(slow, queue=queue)
    for i in range(4):
        queue.publish(Job(f"j{i}", "s1", {}))
    assert w.run_once("c1") == 4
    assert stolen == []
