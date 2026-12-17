"""PendingActions on Valkey: one JSON key per action with a TTL, an index set, and a set-if-absent decision.

Keys (the gateway's ACL allows ``approval:*`` only):
- ``<prefix>:<id>``: the action, expiring with it (Valkey drops it; ``get`` also checks the clock);
- ``<prefix>:<id>:decision``: ``SET NX``: whoever sets it first decides, everyone else gets a conflict;
- ``<prefix>:pending``: ids not yet decided, pruned as they expire or get decided."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import datetime

import redis

from supplychain.domain.approval import Decision, PendingAction


class ValkeyPendingActions:
    def __init__(self, client: redis.Redis, clock: Callable[[], datetime], prefix: str = "approval") -> None:
        self._client = client
        self._clock = clock
        self._prefix = prefix

    def add(self, action: PendingAction) -> None:
        ttl = max(1, int((action.expires_at - self._clock()).total_seconds()))
        pipe = self._client.pipeline()
        pipe.set(self._key(action.id), _dump(action), ex=ttl)
        pipe.sadd(self._index, action.id)
        pipe.execute()

    def get(self, action_id: str) -> PendingAction | None:
        raw = self._client.get(self._key(action_id))
        if raw is None:
            return None
        action = _load(raw)
        return None if action.expired(self._clock()) else action

    def pending(self) -> Sequence[PendingAction]:
        live: list[PendingAction] = []
        for raw_id in self._client.smembers(self._index):
            action_id = raw_id.decode() if isinstance(raw_id, bytes) else str(raw_id)
            action = self.get(action_id)
            if action is None or self._client.exists(self._decision(action_id)):
                self._client.srem(self._index, action_id)
                continue
            live.append(action)
        return sorted(live, key=lambda a: a.created_at)

    def decide(self, action_id: str, decision: Decision, by: str) -> bool:
        action = self.get(action_id)
        if action is None:
            return False
        ttl = max(1, int((action.expires_at - self._clock()).total_seconds()))
        won = self._client.set(
            self._decision(action_id), json.dumps({"decision": decision.value, "by": by}), nx=True, ex=ttl
        )
        if won:
            self._client.srem(self._index, action_id)
        return bool(won)

    def undecide(self, action_id: str) -> None:
        pipe = self._client.pipeline()
        pipe.delete(self._decision(action_id))
        pipe.sadd(self._index, action_id)  # pending() prunes it again if it has expired meanwhile
        pipe.execute()

    @property
    def _index(self) -> str:
        return f"{self._prefix}:pending"

    def _key(self, action_id: str) -> str:
        return f"{self._prefix}:{action_id}"

    def _decision(self, action_id: str) -> str:
        return f"{self._prefix}:{action_id}:decision"


def _dump(a: PendingAction) -> str:
    return json.dumps(
        {
            "id": a.id,
            "kind": a.kind,
            "payload": dict(a.payload),
            "requested_by": a.requested_by,
            "created_at": a.created_at.isoformat(),
            "expires_at": a.expires_at.isoformat(),
        }
    )


def _load(raw: bytes | str) -> PendingAction:
    d = json.loads(raw)
    return PendingAction(
        d["id"],
        d["kind"],
        d["payload"],
        d["requested_by"],
        datetime.fromisoformat(d["created_at"]),
        datetime.fromisoformat(d["expires_at"]),
    )
