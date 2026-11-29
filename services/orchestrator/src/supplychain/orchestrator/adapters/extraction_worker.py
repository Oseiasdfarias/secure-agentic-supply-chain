"""ExtractionScheduler on threads: extraction runs after a delay, like AgentCore's asynchronous strategies.

Calls for the same (actor, session) inside the delay collapse into one run over the latest events.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

Extract = Callable[[str, str], Any]


class ThreadExtractionScheduler:
    def __init__(self, extract: Extract, delay_seconds: float) -> None:
        self._extract = extract
        self._delay = delay_seconds
        self._lock = threading.Lock()
        self._pending: dict[tuple[str, str], threading.Timer] = {}

    def schedule(self, actor_id: str, session_id: str) -> None:
        key = (actor_id, session_id)
        with self._lock:
            previous = self._pending.pop(key, None)
            if previous is not None:
                previous.cancel()
            timer = threading.Timer(self._delay, self._run, args=key)
            timer.daemon = True
            self._pending[key] = timer
            timer.start()

    def _run(self, actor_id: str, session_id: str) -> None:
        with self._lock:
            self._pending.pop((actor_id, session_id), None)
        try:
            self._extract(actor_id, session_id)
        except Exception as e:  # logged by type only: the message may carry conversation text
            logger.error("memory extraction failed: %s", type(e).__name__)

    def flush(self) -> None:
        """Run every pending extraction now (tests and shutdown)."""
        with self._lock:
            pending, self._pending = self._pending, {}
        for (actor_id, session_id), timer in pending.items():
            timer.cancel()
            self._run(actor_id, session_id)
