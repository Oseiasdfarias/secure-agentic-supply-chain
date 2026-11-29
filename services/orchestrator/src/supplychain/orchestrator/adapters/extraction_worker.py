"""ExtractionScheduler on one worker thread: extraction runs after a delay, like AgentCore's asynchronous
strategies, and **one at a time**.

- Calls for the same (actor, session) inside the delay collapse into one run over the latest events.
- The queue is bounded: the session id comes from the caller, so a client inventing ids could otherwise
  turn every request into another concurrent LLM call. Work beyond the bound is dropped and counted.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

Extract = Callable[[str, str], Any]
Key = tuple[str, str]
MAX_PENDING = 100


class ThreadExtractionScheduler:
    def __init__(self, extract: Extract, delay_seconds: float, max_pending: int = MAX_PENDING) -> None:
        self._extract = extract
        self._delay = delay_seconds
        self._max_pending = max_pending
        self._due: dict[Key, float] = {}  # insertion order = first scheduled
        self._cond = threading.Condition()
        self._run_lock = threading.Lock()  # one extraction at a time, worker or flush
        self.dropped = 0
        self._worker = threading.Thread(target=self._loop, name="memory-extraction", daemon=True)
        self._worker.start()

    def schedule(self, actor_id: str, session_id: str) -> None:
        key = (actor_id, session_id)
        with self._cond:
            if key not in self._due and len(self._due) >= self._max_pending:
                self.dropped += 1
                logger.warning("memory extraction queue full: dropped one session")
                return
            self._due.pop(key, None)  # rescheduling moves it to the back with a new due time
            self._due[key] = time.monotonic() + self._delay
            self._cond.notify()

    def _next_due(self) -> Key | None:
        """The earliest due key, if it is due now (call with the condition held)."""
        if not self._due:
            return None
        key = min(self._due, key=self._due.__getitem__)
        return key if self._due[key] <= time.monotonic() else None

    def _loop(self) -> None:
        while True:
            with self._cond:
                key = self._next_due()
                while key is None:
                    timeout = min(self._due.values()) - time.monotonic() if self._due else None
                    self._cond.wait(timeout)
                    key = self._next_due()
                del self._due[key]
            self._run(*key)

    def _run(self, actor_id: str, session_id: str) -> None:
        with self._run_lock:
            try:
                trace = self._extract(actor_id, session_id)
            except Exception as e:  # logged by type only: the message may carry conversation text
                logger.error("memory extraction failed: %s", type(e).__name__)
                return
        for event in trace or ():
            if getattr(event, "action", "") == "extraction_failed":
                logger.error("memory extraction_failed: %s", event.detail)

    def flush(self) -> None:
        """Run every pending extraction now, in the caller's thread (tests and shutdown)."""
        with self._cond:
            pending, self._due = list(self._due), {}
        for actor_id, session_id in pending:
            self._run(actor_id, session_id)
        with self._run_lock:  # and wait for one the worker may be running
            pass
