"""Server-side sessions: the browser holds only an unguessable id; the persona is fixed when it starts."""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable

from supplychain.bff.application.model import Persona, Session

SESSION_TTL_SECONDS = 8 * 3600
MAX_SESSIONS = 10_000


class Sessions:
    def __init__(
        self, ttl_seconds: float = SESSION_TTL_SECONDS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._sessions: dict[str, tuple[Session, float]] = {}
        self._lock = threading.Lock()  # handlers run on a thread pool

    def start(self, persona: Persona, username: str = "") -> Session:
        with self._lock:
            self._evict()
            session = Session(secrets.token_urlsafe(32), persona, secrets.token_urlsafe(32), username)
            self._sessions[session.id] = (session, self._clock() + self._ttl)
            return session

    def get(self, session_id: str | None) -> Session | None:
        with self._lock:
            entry = self._sessions.get(session_id or "")
        if entry is None or entry[1] <= self._clock():
            return None
        return entry[0]

    def end(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def end_person(self, username: str) -> int:
        """Sign a person out everywhere (account disabled, role or password changed); how many sessions."""
        with self._lock:
            gone = [k for k, (s, _) in self._sessions.items() if username and s.username == username]
            for key in gone:
                del self._sessions[key]
            return len(gone)

    def _evict(self) -> None:
        now = self._clock()
        for key in [k for k, (_, expires) in self._sessions.items() if expires <= now]:
            del self._sessions[key]
        while len(self._sessions) >= MAX_SESSIONS:  # oldest first
            del self._sessions[next(iter(self._sessions))]
