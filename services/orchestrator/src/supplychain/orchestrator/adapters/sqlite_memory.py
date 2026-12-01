"""MemoryStore on SQLite: a local stand-in for AgentCore Memory (expiring events, records per namespace)."""

from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from supplychain.orchestrator.application.memory import MemoryRecord, Strategy, Turn, relevance

MEMORY_ID = re.compile(r"[a-z0-9_]{1,48}")  # AgentCore memory names: no hyphen
MIN_EXPIRY, MAX_EXPIRY = timedelta(days=3), timedelta(days=3650)
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id TEXT NOT NULL, actor_id TEXT NOT NULL,
  session_id TEXT NOT NULL, role TEXT NOT NULL, text TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_session ON events (memory_id, actor_id, session_id, id);
CREATE TABLE IF NOT EXISTS records (
  id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id TEXT NOT NULL, namespace TEXT NOT NULL,
  strategy TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL,
  UNIQUE (memory_id, namespace, content));
"""


def _utcnow() -> datetime:
    return datetime.now(UTC)


class SqliteMemoryStore:
    def __init__(
        self,
        path: Path,
        memory_id: str,
        event_expiry: timedelta,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        if not MEMORY_ID.fullmatch(memory_id):
            raise ValueError("memory id must match [a-z0-9_]+ (no hyphen, like AgentCore)")
        if not MIN_EXPIRY <= event_expiry <= MAX_EXPIRY:
            raise ValueError("event expiry must be between 3 and 3650 days")
        self._path, self._id, self._expiry, self._clock = path, memory_id, event_expiry, clock
        path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))  # private before the first byte
        os.chmod(path, 0o600)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # one connection per call: safe from the request thread and the extraction worker alike
        with closing(sqlite3.connect(self._path, timeout=5)) as db, db:
            yield db

    def create_event(self, actor_id: str, session_id: str, turns: Sequence[Turn]) -> None:
        expires = (self._clock() + self._expiry).isoformat()
        rows = [(self._id, actor_id, session_id, t.role, t.text, expires) for t in turns]
        with self._connect() as db:
            db.executemany(
                "INSERT INTO events (memory_id, actor_id, session_id, role, text, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )

    def list_events(self, actor_id: str, session_id: str, max_results: int) -> list[Turn]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT role, text FROM events WHERE memory_id = ? AND actor_id = ? AND session_id = ?"
                " AND expires_at > ? ORDER BY id DESC LIMIT ?",
                (self._id, actor_id, session_id, self._clock().isoformat(), max_results),
            ).fetchall()
        return [Turn(role, text) for role, text in reversed(rows)]

    def purge_expired(self) -> int:
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM events WHERE memory_id = ? AND expires_at <= ?",
                (self._id, self._clock().isoformat()),
            )
            return cur.rowcount

    def purge_token(self, actor_id: str, token: str) -> int:
        # instr, not LIKE: '_' in a token is a LIKE wildcard. The actor's records live under its own prefix.
        prefix = f"supplychain/user/{actor_id}/"
        with self._connect() as db:
            events = db.execute(
                "DELETE FROM events WHERE memory_id = ? AND actor_id = ? AND instr(text, ?) > 0",
                (self._id, actor_id, token),
            ).rowcount
            records = db.execute(
                "DELETE FROM records WHERE memory_id = ? AND substr(namespace, 1, ?) = ?"
                " AND instr(content, ?) > 0",
                (self._id, len(prefix), prefix, token),
            ).rowcount
        return events + records

    def save_records(self, records: Sequence[MemoryRecord]) -> None:
        rows = [
            (self._id, r.namespace, r.strategy.value, r.content, r.created_at.isoformat()) for r in records
        ]
        with self._connect() as db:
            db.executemany(
                "INSERT OR IGNORE INTO records (memory_id, namespace, strategy, content, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                rows,
            )

    def retrieve_records(self, namespace: str, query: str, top_k: int) -> list[MemoryRecord]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT namespace, strategy, content, created_at FROM records"
                " WHERE memory_id = ? AND namespace = ? ORDER BY id DESC",
                (self._id, namespace),
            ).fetchall()
        found = [MemoryRecord(ns, Strategy(s), c, datetime.fromisoformat(t)) for ns, s, c, t in rows]
        ranked = sorted(found, key=lambda r: -relevance(query, r.content))  # stable: newest first on ties
        return ranked[:top_k]
