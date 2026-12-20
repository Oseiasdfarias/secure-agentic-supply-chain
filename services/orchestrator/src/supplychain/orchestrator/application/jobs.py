"""Asynchronous questions (P12, ADR 0019): a queue delivers jobs at least once; the worker runs each once.

- **Once:** a job is done when its result is stored under its id. A redelivered job whose result exists is
  acknowledged without running. A job that crashed before storing its result runs again, and its writes
  are still deduplicated downstream, because the job id is the question's idempotency key.
- **Order:** one message at a time per session, in queue order (an SQS FIFO ``MessageGroupId``). Sessions
  run side by side. Across several workers, ``claims`` (P16, ADR 0028) gives each session one owner at a time:
  a worker claims the session before its jobs, renews the lease while they run, and stores each result fenced
  by the claim's token, so a worker that stalled past its lease cannot overwrite the new owner's work.
- **Failure:** a job whose handler raises is not acknowledged; it stays pending until a worker reclaims it.
  After ``max_attempts`` failures it is given up: an error is stored as its result and it is acknowledged,
  so one poison message cannot block its session forever (the dead-letter queue of SQS).
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Protocol

from supplychain.orchestrator.application.claims import SESSION_LEASE, Claim, TaskClaims

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Job:
    id: str  # unique per question; also its idempotency key downstream
    session_id: str  # the ordering group
    payload: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Delivery:
    job: Job
    receipt: str  # the queue's handle for acknowledging this delivery (a stream entry id)


class JobQueue(Protocol):
    def publish(self, job: Job) -> str: ...
    def receive(self, consumer: str, count: int, block_ms: int) -> Sequence[Delivery]:
        """New deliveries for this consumer, in queue order."""
        ...

    def reclaim(self, consumer: str, min_idle_ms: int, count: int) -> Sequence[Delivery]:
        """Deliveries another consumer took and did not acknowledge for ``min_idle_ms``."""
        ...

    def touch(self, consumer: str, deliveries: Sequence[Delivery]) -> None:
        """Reset the idle time of deliveries this consumer holds: they wait their turn, they are not lost."""
        ...

    def release(self, consumer: str, deliveries: Sequence[Delivery]) -> None:
        """Hand back deliveries this consumer cannot run now: the next ``reclaim`` of any consumer takes them,
        however short its idle time, so they do not wait out the reclaim time of a consumer that is alive."""
        ...

    def ack(self, delivery: Delivery) -> None:
        """Done: the entry is removed, so the caller's token it carries does not linger."""
        ...


class Results(Protocol):
    def put(self, job_id: str, result: Mapping[str, Any], fence: Claim | None = None) -> bool:
        """Store the result; with ``fence``, only while that claim is current (False: nothing stored)."""
        ...

    def get(self, job_id: str) -> dict[str, Any] | None: ...
    def failed(self, job_id: str) -> int:
        """Record one failed run of this job; return how many there have been. Deliveries are not counted:
        a job redelivered while it waits behind a failing one in its session never ran."""
        ...


Handler = Callable[[Job], Mapping[str, Any]]
GIVEN_UP = {"error": "could not answer; please ask again"}


class Worker:
    def __init__(  # noqa: PLR0913 - the claims are optional: without them the worker is the P12 one
        self,
        queue: JobQueue,
        results: Results,
        handle: Handler,
        max_parallel: int = 4,
        max_attempts: int = 5,
        *,
        claims: TaskClaims | None = None,
        owner: str = "",
        lease: timedelta = SESSION_LEASE,
    ) -> None:
        self._claims = claims
        self._owner = owner
        self._lease = lease
        self._max_attempts = max_attempts
        self._queue = queue
        self._results = results
        self._handle = handle
        self._max_parallel = max_parallel

    def run_once(
        self, consumer: str, block_ms: int = 1000, batch: int = 16, reclaim_idle_ms: int = 600_000
    ) -> int:
        """Take a batch (stale deliveries first), run it, return how many deliveries were acknowledged."""
        deliveries = [
            *self._queue.reclaim(consumer, reclaim_idle_ms, batch),
            *self._queue.receive(consumer, batch, block_ms),
        ]
        by_session: dict[str, list[Delivery]] = defaultdict(list)
        for d in deliveries:  # queue order is kept inside each session
            by_session[d.job.session_id].append(d)
        if not by_session:
            return 0
        with ThreadPoolExecutor(max_workers=min(self._max_parallel, len(by_session))) as pool:
            done = pool.map(lambda ds: self._run_session(consumer, ds), by_session.values())
            return sum(done)

    def _run_session(self, consumer: str, deliveries: list[Delivery]) -> int:
        if self._claims is None:
            return self._run_jobs(consumer, deliveries, None)
        session = deliveries[0].job.session_id
        claim = self._claims.claim(f"session:{session}", self._owner or consumer, self._lease)
        if claim is None:  # another worker runs this session: hand its jobs back for the next poll to take,
            # rather than leaving them pending on this consumer until the reclaim time (10 min) runs out
            self._queue.release(consumer, deliveries)
            log.info("session %s: held by another worker, %d job(s) handed back", session, len(deliveries))
            return 0
        stop = threading.Event()
        beat = threading.Thread(target=self._heartbeat, args=(claim, stop), daemon=True)
        beat.start()
        try:
            return self._run_jobs(consumer, deliveries, claim)
        finally:
            stop.set()
            beat.join()
            self._claims.release(claim)

    def _heartbeat(self, claim: Claim, stop: threading.Event) -> None:
        """Renew the lease while the session's jobs run: a job slower than the lease keeps its session."""
        if self._claims is None:
            return
        while not stop.wait(self._lease.total_seconds() / 3):
            try:
                renewed = self._claims.renew(claim, self._lease)
            except Exception:  # the store is down: the lease lapses and the fenced put drops the result
                log.exception("session %s: lease renewal failed; the result will be dropped", claim.resource)
                return
            if renewed is None:
                log.warning("session %s: lease lost while running", claim.resource)
                return

    def _run_jobs(self, consumer: str, deliveries: list[Delivery], claim: Claim | None) -> int:
        acked = 0
        for i, d in enumerate(deliveries):
            if claim is not None and self._claims is not None and not self._claims.holds(claim):
                log.warning("session %s: lease lost, %d job(s) left", claim.resource, len(deliveries) - i)
                break
            # this one and those behind it are held, not stuck: keep them from being reclaimed while they
            # wait, so no message idles longer than one run (the budget) against the reclaim time
            self._queue.touch(consumer, deliveries[i:])
            if not self._run(d, claim):
                break  # keep the session's order: later messages wait for this one's redelivery
            acked += 1
        if claim is not None and self._claims is not None and acked:
            self._claims.done(claim, {"last_job": deliveries[acked - 1].job.id})
        return acked

    def _run(self, d: Delivery, claim: Claim | None = None) -> bool:
        if self._results.get(d.job.id) is not None:  # already done: a duplicate delivery
            self._queue.ack(d)
            log.info("job %s: duplicate delivery, acknowledged without running", d.job.id)
            return True
        try:
            result = self._handle(d.job)
        except Exception:
            if self._results.failed(d.job.id) < self._max_attempts:
                log.exception("job %s failed; left pending for a retry", d.job.id)
                return False
            log.exception("job %s: given up after %d failures", d.job.id, self._max_attempts)
            result = GIVEN_UP
        if not self._results.put(d.job.id, result, fence=claim):
            log.warning("job %s: lost session %s, result dropped", d.job.id, d.job.session_id)
            return False
        self._queue.ack(d)
        return True
