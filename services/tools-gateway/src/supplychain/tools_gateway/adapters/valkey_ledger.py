"""ApprovalLedger on Valkey: the decision and the order in one Lua script (P15, ADR 0027).

Keys (the gateway's ACL allows ``approval:*`` only):
- ``<prefix>:<id>``: the record as JSON; it expires with the action while pending, and is kept for
  ``RECORD_RETENTION`` once decided (``get`` also checks the clock);
- ``<prefix>:pending``: ids not yet decided, pruned as they expire or get decided;
- ``<prefix>:orders``: the orders, one JSON per approved record.

``decide`` reads and checks the record in Python (pending, unexpired, intact), then runs one script that
stores it only if the record is still byte for byte what was checked: a compare-and-set. Valkey runs a script
whole or not at all, so there is no moment with a decision and no order, or an order and no decision."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

import redis

from supplychain.domain.approval import RECORD_RETENTION, ApprovalRecord, Decision, PendingAction, Status
from supplychain.domain.catalog import Sku
from supplychain.domain.procurement import ReorderRequest

STATUS = {Decision.APPROVE: Status.APPROVED, Decision.REJECT: Status.REJECTED}

# KEYS: record, pending set, orders list. ARGV: checked raw record, decided record, order JSON or "", ttl s.
DECIDE = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[4])
if ARGV[3] ~= '' then redis.call('RPUSH', KEYS[3], ARGV[3]) end
redis.call('SREM', KEYS[2], cjson.decode(ARGV[2]).id)
return 1
"""


class ValkeyApprovalLedger:
    def __init__(self, client: redis.Redis, clock: Callable[[], datetime], prefix: str = "approval") -> None:
        self._client = client
        self._clock = clock
        self._prefix = prefix
        self._decide = client.register_script(DECIDE)

    def request(self, record: ApprovalRecord) -> None:
        ttl = max(1, int((record.action.expires_at - self._clock()).total_seconds()))
        pipe = self._client.pipeline()
        pipe.set(self._key(record.action.id), _dump(record), ex=ttl)
        pipe.sadd(self._index, record.action.id)
        pipe.execute()

    def get(self, approval_id: str) -> ApprovalRecord | None:
        raw = self._client.get(self._key(approval_id))
        return None if raw is None else self._visible(_load(raw))

    def pending(self) -> Sequence[ApprovalRecord]:
        live: list[ApprovalRecord] = []
        for raw_id in self._client.smembers(self._index):
            approval_id = raw_id.decode() if isinstance(raw_id, bytes) else str(raw_id)
            r = self.get(approval_id)
            if r is None or r.status is not Status.PENDING:
                self._client.srem(self._index, approval_id)
                continue
            live.append(r)
        return sorted(live, key=lambda r: r.action.created_at)

    def decide(
        self, approval_id: str, decision: Decision, by: str, at: datetime, order: ReorderRequest | None
    ) -> bool:
        key = self._key(approval_id)
        raw = self._client.get(key)
        if raw is None:
            return False
        r = _load(raw)
        if r.status is not Status.PENDING or r.action.expired(self._clock()) or not r.intact():
            return False
        decided = ApprovalRecord(
            r.action, r.args_hash, r.evidence, STATUS[decision], by, at, at if order is not None else None
        )
        ttl = max(1, int((at + RECORD_RETENTION - self._clock()).total_seconds()))
        args = [raw, _dump(decided), _dump_order(order) if order is not None else "", ttl]
        return bool(self._decide(keys=[key, self._index, self._orders], args=args))

    def orders(self) -> Sequence[ReorderRequest]:
        return [_load_order(raw) for raw in self._client.lrange(self._orders, 0, -1)]

    def _visible(self, r: ApprovalRecord) -> ApprovalRecord | None:
        now = self._clock()
        if r.status is Status.PENDING:
            return None if r.action.expired(now) else r
        if r.decided_at is None:
            return None
        return r if now < r.decided_at + RECORD_RETENTION else None

    @property
    def _index(self) -> str:
        return f"{self._prefix}:pending"

    @property
    def _orders(self) -> str:
        return f"{self._prefix}:orders"

    def _key(self, approval_id: str) -> str:
        return f"{self._prefix}:{approval_id}"


def _iso(t: datetime | None) -> str:
    return t.isoformat() if t is not None else ""


def _time(s: str) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def _dump(r: ApprovalRecord) -> str:
    a = r.action
    return json.dumps(
        {
            "id": a.id,
            "kind": a.kind,
            "payload": dict(a.payload),
            "requested_by": a.requested_by,
            "created_at": a.created_at.isoformat(),
            "expires_at": a.expires_at.isoformat(),
            "args_hash": r.args_hash,
            "evidence": dict(r.evidence),
            "status": r.status.value,
            "decided_by": r.decided_by,
            "decided_at": _iso(r.decided_at),
            "executed_at": _iso(r.executed_at),
        },
        sort_keys=True,
    )


def _load(raw: bytes | str) -> ApprovalRecord:
    d: dict[str, Any] = json.loads(raw)
    action = PendingAction(
        d["id"],
        d["kind"],
        d["payload"],
        d["requested_by"],
        datetime.fromisoformat(d["created_at"]),
        datetime.fromisoformat(d["expires_at"]),
    )
    return ApprovalRecord(
        action,
        d["args_hash"],
        d["evidence"],
        Status(d["status"]),
        d["decided_by"],
        _time(d["decided_at"]),
        _time(d["executed_at"]),
    )


def _dump_order(o: ReorderRequest) -> str:
    return json.dumps(
        {
            "sku": o.sku.value,
            "qty": o.qty,
            "requested_by": o.requested_by,
            "created_at": o.created_at.isoformat(),
            "approval_id": o.approval_id,
            "approved_by": o.approved_by,
        },
        sort_keys=True,
    )


def _load_order(raw: bytes | str) -> ReorderRequest:
    d: dict[str, Any] = json.loads(raw)
    return ReorderRequest(
        Sku(d["sku"]),
        d["qty"],
        d["requested_by"],
        datetime.fromisoformat(d["created_at"]),
        d["approval_id"],
        d["approved_by"],
    )
