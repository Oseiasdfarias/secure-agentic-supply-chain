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
