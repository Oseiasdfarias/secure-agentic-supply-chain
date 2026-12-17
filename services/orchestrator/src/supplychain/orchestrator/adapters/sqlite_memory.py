"""MemoryStore on SQLite: a local stand-in for AgentCore Memory (expiring events, records per namespace).

P08 (ADR 0024): with an embedder, each record gets a vector (float32 BLOB in ``record_vectors``, tagged with
the model that made it). Recall ranks a namespace by cosine to the query, computed here: a namespace holds
hundreds of records, not millions. A new fact that ``consolidates`` with a stored one updates it instead of
adding a near-copy. Memory is a convenience: if the embedder fails, the store works as it did before P08
(word overlap, exact dedup) and the missing vectors are filled at the next recall.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from array import array
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from supplychain.orchestrator.application.conversations import Conversation, StoredTurn
from supplychain.orchestrator.application.memory import (
    Embedder,
    MemoryRecord,
    Strategy,
    Turn,
    consolidates,
    cosine,
    namespace,
    relevance,
)
from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.pii.model import TOKEN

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
CREATE TABLE IF NOT EXISTS event_details (
  event_id INTEGER PRIMARY KEY, at TEXT NOT NULL, trace TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversation_titles (
  memory_id TEXT NOT NULL, actor_id TEXT NOT NULL, session_id TEXT NOT NULL, title TEXT NOT NULL,
  PRIMARY KEY (memory_id, actor_id, session_id));
CREATE TABLE IF NOT EXISTS vault_epoch (memory_id TEXT PRIMARY KEY, epoch TEXT NOT NULL);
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

    def create_event(
        self, actor_id: str, session_id: str, turns: Sequence[Turn], trace: Sequence[TraceEvent] = ()
    ) -> None:
        now = self._clock()
        expires, steps = (now + self._expiry).isoformat(), json.dumps([e.to_dict() for e in trace])
        with self._connect() as db:
            for t in turns:
                event = db.execute(
                    "INSERT INTO events (memory_id, actor_id, session_id, role, text, expires_at)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (self._id, actor_id, session_id, t.role, t.text, expires),
                ).lastrowid
                db.execute(
                    "INSERT INTO event_details (event_id, at, trace) VALUES (?, ?, ?)",
                    (event, now.isoformat(), steps if t.role == "assistant" else "[]"),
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
            self._drop_leftovers(db)
            return cur.rowcount

    @staticmethod
    def _drop_leftovers(db: sqlite3.Connection) -> None:
        """Details and titles of events that are gone."""
        db.execute("DELETE FROM event_details WHERE event_id NOT IN (SELECT id FROM events)")
        db.execute(
            "DELETE FROM conversation_titles WHERE NOT EXISTS (SELECT 1 FROM events e WHERE"
            " e.memory_id = conversation_titles.memory_id AND e.actor_id = conversation_titles.actor_id"
            " AND e.session_id = conversation_titles.session_id)"
        )

    def purge_token(self, actor_id: str, token: str) -> int:
        # instr and substr, not LIKE: '_' in a token or an actor is a LIKE wildcard. A client's pseudonyms are
        # shared by its people, so their memories ("client@person") are purged with the client's own.
        people = f"{actor_id}@"
        whose = "(actor_id = ? OR substr(actor_id, 1, ?) = ?)"
        owner = (self._id, actor_id, len(people), people)
        root = f"supplychain/user/{actor_id}"
        with self._connect() as db:
            events = db.execute(
                f"DELETE FROM events WHERE memory_id = ? AND {whose} AND instr(text, ?) > 0",  # noqa: S608
                (*owner, token),
            ).rowcount
            db.execute(
                f"DELETE FROM conversation_titles WHERE memory_id = ? AND {whose} AND instr(title, ?) > 0",  # noqa: S608
                (*owner, token),
            )
            mentions = (
                "FROM records WHERE memory_id = ? AND substr(namespace, 1, ?) IN (?, ?)"
                " AND instr(content, ?) > 0"
            )
            args = (self._id, len(root) + 1, f"{root}/", f"{root}@", token)
            db.execute(f"DELETE FROM record_vectors WHERE record_id IN (SELECT id {mentions})", args)  # noqa: S608
            records = db.execute(f"DELETE {mentions}", args).rowcount
            self._drop_leftovers(db)
        return events + records

    def align_vault(self, epoch: str) -> None:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")  # two requests may notice the new epoch at once
            known = db.execute("SELECT epoch FROM vault_epoch WHERE memory_id = ?", (self._id,)).fetchone()
            if known is not None and known[0] == epoch:
                return
            for table, key, column in (
                ("events", "id", "text"),
                ("conversation_titles", "rowid", "title"),
            ):
                rows = db.execute(
                    f"SELECT {key}, {column} FROM {table} WHERE memory_id = ?",  # noqa: S608
                    (self._id,),
                ).fetchall()
                db.executemany(
                    f"UPDATE {table} SET {column} = ? WHERE {key} = ?",  # noqa: S608
                    [(TOKEN.sub(r"[\1]", text), row) for row, text in rows if TOKEN.search(text)],
                )
            stale = [
                (row,)
                for row, text in db.execute(
                    "SELECT id, content FROM records WHERE memory_id = ?", (self._id,)
                )
                if TOKEN.search(text)
            ]  # a fact about someone nobody can name any more is of no use
            db.executemany("DELETE FROM record_vectors WHERE record_id = ?", stale)
            db.executemany("DELETE FROM records WHERE id = ?", stale)
            db.execute(
                "INSERT OR REPLACE INTO vault_epoch (memory_id, epoch) VALUES (?, ?)", (self._id, epoch)
            )

    # --- conversations: the same events, seen as a list of chats ---------------------------------------

    def list_conversations(self, actor_id: str, limit: int) -> list[Conversation]:
        now = self._clock().isoformat()
        with self._connect() as db:
            rows = db.execute(
                "SELECT e.session_id, MAX(e.id),"
                " (SELECT title FROM conversation_titles t WHERE t.memory_id = e.memory_id"
                "  AND t.actor_id = e.actor_id AND t.session_id = e.session_id),"
                " (SELECT f.text FROM events f WHERE f.memory_id = e.memory_id AND f.actor_id = e.actor_id"
                "  AND f.session_id = e.session_id AND f.role = 'user' AND f.expires_at > ?"
                "  ORDER BY f.id LIMIT 1),"
                " MAX(e.expires_at)"
                " FROM events e WHERE e.memory_id = ? AND e.actor_id = ? AND e.expires_at > ?"
                " GROUP BY e.session_id ORDER BY MAX(e.id) DESC LIMIT ?",
                (now, self._id, actor_id, now, limit),
            ).fetchall()
        return [
            Conversation(session, title or first or "", datetime.fromisoformat(expires) - self._expiry)
            for session, _, title, first, expires in rows
        ]

    def read_conversation(self, actor_id: str, session_id: str, limit: int) -> list[StoredTurn]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT e.role, e.text, e.expires_at, d.at, d.trace FROM events e"
                " LEFT JOIN event_details d ON d.event_id = e.id"
                " WHERE e.memory_id = ? AND e.actor_id = ? AND e.session_id = ? AND e.expires_at > ?"
                " ORDER BY e.id DESC LIMIT ?",
                (self._id, actor_id, session_id, self._clock().isoformat(), limit),
            ).fetchall()
        return [
            StoredTurn(
                role,
                text,
                datetime.fromisoformat(at) if at else datetime.fromisoformat(expires) - self._expiry,
                tuple(json.loads(trace or "[]")),
            )
            for role, text, expires, at, trace in reversed(rows)
        ]

    def rename_conversation(self, actor_id: str, session_id: str, title: str) -> bool:
        with self._connect() as db:
            if not self._owns(db, actor_id, session_id):
                return False
            db.execute(
                "INSERT OR REPLACE INTO conversation_titles (memory_id, actor_id, session_id, title)"
                " VALUES (?, ?, ?, ?)",
                (self._id, actor_id, session_id, title),
            )
        return True

    def delete_conversation(self, actor_id: str, session_id: str) -> bool:
        summary = namespace(Strategy.SUMMARY, actor_id, session_id)
        with self._connect() as db:
            if not self._owns(db, actor_id, session_id):
                return False
            db.execute(
                "DELETE FROM events WHERE memory_id = ? AND actor_id = ? AND session_id = ?",
                (self._id, actor_id, session_id),
            )
            mine = "FROM records WHERE memory_id = ? AND namespace = ?"
            db.execute(
                f"DELETE FROM record_vectors WHERE record_id IN (SELECT id {mine})",  # noqa: S608
                (self._id, summary),
            )
            db.execute(f"DELETE {mine}", (self._id, summary))
            self._drop_leftovers(db)
        return True

    def _owns(self, db: sqlite3.Connection, actor_id: str, session_id: str) -> bool:
        return (
            db.execute(
                "SELECT 1 FROM events WHERE memory_id = ? AND actor_id = ? AND session_id = ?"
                " AND expires_at > ? LIMIT 1",
                (self._id, actor_id, session_id, self._clock().isoformat()),
            ).fetchone()
            is not None
        )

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
