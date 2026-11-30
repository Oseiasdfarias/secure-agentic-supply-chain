import threading

from supplychain.orchestrator.adapters.extraction_worker import ThreadExtractionScheduler


def test_debounces_calls_for_the_same_session():
    calls: list[tuple[str, str]] = []
    scheduler = ThreadExtractionScheduler(lambda a, s: calls.append((a, s)) or [], delay_seconds=60)
    scheduler.schedule("a", "s1")
    scheduler.schedule("a", "s1")
    scheduler.schedule("a", "s2")
    scheduler.flush()
    assert sorted(calls) == [("a", "s1"), ("a", "s2")]


def test_runs_after_the_delay():
    done = threading.Event()
    scheduler = ThreadExtractionScheduler(lambda a, s: done.set() or [], delay_seconds=0.01)
    scheduler.schedule("a", "s1")
    assert done.wait(2)


def test_a_failing_extraction_does_not_kill_the_scheduler():
    calls: list[str] = []

    def extract(actor: str, session: str):
        calls.append(session)
        if session == "bad":
            raise RuntimeError("boom 529.982.247-25")
        return []

    scheduler = ThreadExtractionScheduler(extract, delay_seconds=60)
    scheduler.schedule("a", "bad")
    scheduler.schedule("a", "good")
    scheduler.flush()
    assert sorted(calls) == ["bad", "good"]


def test_extractions_run_one_at_a_time_and_the_queue_is_bounded():
    running, peak, release = [0], [0], threading.Event()
    lock = threading.Lock()

    def extract(actor, session):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        release.wait(2)
        with lock:
            running[0] -= 1

    scheduler = ThreadExtractionScheduler(extract, delay_seconds=0, max_pending=5)
    for i in range(50):  # a client inventing session ids
        scheduler.schedule("a", f"s{i}")
    release.set()
    scheduler.flush()
    assert peak[0] == 1
    assert scheduler.dropped >= 44


def test_failures_are_logged_by_type_without_values(caplog):
    def extract(actor, session):
        raise RuntimeError("boom 529.982.247-25")

    scheduler = ThreadExtractionScheduler(extract, delay_seconds=60)
    scheduler.schedule("a", "s1")
    scheduler.flush()
    assert "RuntimeError" in caplog.text
    assert "529.982.247-25" not in caplog.text


def test_failed_extraction_trace_is_logged(caplog):
    from supplychain.security.guardrails.model import TraceEvent

    scheduler = ThreadExtractionScheduler(
        lambda a, s: [TraceEvent("memory", "extraction_failed", "ConnectionError")], delay_seconds=60
    )
    scheduler.schedule("a", "s1")
    scheduler.flush()
    assert "extraction_failed" in caplog.text


def test_the_worker_survives_a_broken_trace():
    calls, done = [], threading.Event()

    def extract(actor, session):
        calls.append(session)
        if session == "bad":
            return 42  # not iterable: must not kill the only worker
        done.set()
        return []

    scheduler = ThreadExtractionScheduler(extract, delay_seconds=0)
    scheduler.schedule("a", "bad")
    scheduler.schedule("a", "good")
    assert done.wait(2)
    assert calls == ["bad", "good"]
