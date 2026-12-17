"""MemoryStore on SQLite: a local stand-in for AgentCore Memory (expiring events, records per namespace).

P08 (ADR 0024): with an embedder, each record gets a vector (float32 BLOB in ``record_vectors``, tagged with
the model that made it). Recall ranks a namespace by cosine to the query, computed here: a namespace holds
hundreds of records, not millions. A new fact that ``consolidates`` with a stored one updates it instead of
adding a near-copy. Memory is a convenience: if the embedder fails, the store works as it did before P08
(word overlap, exact dedup) and the missing vectors are filled at the next recall.
"""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from array import array
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from supplychain.orchestrator.application.memory import (
    Embedder,
    MemoryRecord,
    Strategy,
    Turn,
    consolidates,
    cosine,
    relevance,
)

log = logging.getLogger(__name__)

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
CREATE TABLE IF NOT EXISTS record_vectors (
  record_id INTEGER PRIMARY KEY, model TEXT NOT NULL, vector BLOB NOT NULL);
"""

Vector = list[float]


def _pack(vector: Vector) -> bytes:
    return array("f", vector).tobytes()


def _unpack(blob: bytes) -> Vector:
    return array("f", blob).tolist()


def _utcnow() -> datetime:
    return datetime.now(UTC)


class SqliteMemoryStore:
    def __init__(  # noqa: PLR0913 - the AgentCore memory settings, a test clock and the optional embedder
        self,
        path: Path,
        memory_id: str,
        event_expiry: timedelta,
        clock: Callable[[], datetime] = _utcnow,
        *,
        embedder: Embedder | None = None,
        embedder_name: str = "",
    ) -> None:
        if not MEMORY_ID.fullmatch(memory_id):
            raise ValueError("memory id must match [a-z0-9_]+ (no hyphen, like AgentCore)")
        if not MIN_EXPIRY <= event_expiry <= MAX_EXPIRY:
            raise ValueError("event expiry must be between 3 and 3650 days")
        self._path, self._id, self._expiry, self._clock = path, memory_id, event_expiry, clock
        self._embedder, self._model = embedder, embedder_name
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
            mentions = (
                "FROM records WHERE memory_id = ? AND substr(namespace, 1, ?) = ? AND instr(content, ?) > 0"
            )
            args = (self._id, len(prefix), prefix, token)
            db.execute(f"DELETE FROM record_vectors WHERE record_id IN (SELECT id {mentions})", args)  # noqa: S608
            records = db.execute(f"DELETE {mentions}", args).rowcount
        return events + records

    def _embed(self, texts: list[str]) -> list[Vector] | None:
        if self._embedder is None or not texts:
            return None
        try:
            return self._embedder.embed(texts)
        except Exception as e:  # memory degrades to words; the answer never waits on it
            log.warning("memory embedder unavailable: %s", type(e).__name__)
            return None

    def save_records(self, records: Sequence[MemoryRecord]) -> None:
        vectors = self._embed([r.content for r in records])
        with self._connect() as db:
            if vectors is None:
                db.executemany(
                    "INSERT OR IGNORE INTO records (memory_id, namespace, strategy, content, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    [
                        (self._id, r.namespace, r.strategy.value, r.content, r.created_at.isoformat())
                        for r in records
                    ],
                )
                return
            stored: dict[str, list[tuple[int, str, Vector]]] = {}
            for record, vector in zip(records, vectors, strict=True):
                rows = stored.setdefault(record.namespace, self._vectors(db, record.namespace))
                self._consolidate(db, rows, record, vector)

    def _vectors(self, db: sqlite3.Connection, ns: str) -> list[tuple[int, str, Vector]]:
        found = db.execute(
            "SELECT r.id, r.content, v.vector FROM records r JOIN record_vectors v ON v.record_id = r.id"
            " WHERE r.memory_id = ? AND r.namespace = ? AND v.model = ?",
            (self._id, ns, self._model),
        ).fetchall()
        return [(i, c, _unpack(v)) for i, c, v in found]

    def _consolidate(
        self,
        db: sqlite3.Connection,
        rows: list[tuple[int, str, Vector]],
        record: MemoryRecord,
        vector: Vector,
    ) -> None:
        """Update the most similar stored fact if the new one says the same thing, else insert it."""
        scored = [(cosine(vector, v), i, c) for i, c, v in rows]
        best = max(scored, default=None)
        values = (record.strategy.value, record.content, record.created_at.isoformat())
        if best is not None and consolidates(best[0], record.content, best[2]):
            record_id = best[1]
            twin = db.execute(  # the same text already stored in a row that was no candidate (no vector yet)
                "SELECT id FROM records WHERE memory_id = ? AND namespace = ? AND content = ? AND id != ?",
                (self._id, record.namespace, record.content, record_id),
            ).fetchone()
            if twin is not None:  # merge: the twin keeps the text, the matched row goes
                db.execute("DELETE FROM record_vectors WHERE record_id = ?", (record_id,))
                db.execute("DELETE FROM records WHERE id = ?", (record_id,))
                record_id = int(twin[0])
            db.execute(
                "UPDATE records SET strategy = ?, content = ?, created_at = ? WHERE id = ?",
                (*values, record_id),
            )
            rows[:] = [row for row in rows if row[0] not in (best[1], record_id)]
        else:
            cur = db.execute(
                "INSERT OR IGNORE INTO records (memory_id, namespace, strategy, content, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (self._id, record.namespace, *values),
            )
            if not cur.rowcount:
                return
            record_id = int(cur.lastrowid or 0)
        self._put_vector(db, record_id, vector)
        rows.append((record_id, record.content, vector))

    def _put_vector(self, db: sqlite3.Connection, record_id: int, vector: Vector) -> None:
        db.execute(
            "INSERT OR REPLACE INTO record_vectors (record_id, model, vector) VALUES (?, ?, ?)",
            (record_id, self._model, _pack(vector)),
        )

    def retrieve_records(self, namespace: str, query: str, top_k: int) -> list[MemoryRecord]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT r.id, r.namespace, r.strategy, r.content, r.created_at, v.model, v.vector"
                " FROM records r LEFT JOIN record_vectors v ON v.record_id = r.id"
                " WHERE r.memory_id = ? AND r.namespace = ? ORDER BY r.id DESC",
                (self._id, namespace),
            ).fetchall()
        found = [MemoryRecord(ns, Strategy(s), c, datetime.fromisoformat(t)) for _, ns, s, c, t, _, _ in rows]
        scores = self._similarities(query, rows) if query.strip() else None
        if scores is None:
            ranked = sorted(found, key=lambda r: -relevance(query, r.content))  # stable: newest first on ties
        else:
            ranked = [r for _, r in sorted(zip(scores, found, strict=True), key=lambda p: -p[0])]
        return ranked[:top_k]

    def _similarities(self, query: str, rows: list[tuple]) -> list[float] | None:  # type: ignore[type-arg]
        """Cosine of each row to the query, filling missing vectors first; None if the embedder fails."""
        missing = [i for i, row in enumerate(rows) if row[6] is None or row[5] != self._model]
        vectors = self._embed([query] + [rows[i][3] for i in missing])
        if vectors is None:
            return None
        query_vector, filled = vectors[0], dict(zip(missing, vectors[1:], strict=True))
        if filled:
            with self._connect() as db:
                for i, vector in filled.items():
                    self._put_vector(db, rows[i][0], vector)
        return [
            cosine(query_vector, filled[i] if i in filled else _unpack(row[6])) for i, row in enumerate(rows)
        ]
