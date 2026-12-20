"""JobQueue on a Valkey Stream with one consumer group, and Results as keys with a TTL (P12, ADR 0019).

XADD publishes; XREADGROUP delivers each entry to one consumer, where it stays pending until XACK;
XAUTOCLAIM hands entries a dead or stuck consumer left pending to another one. On AWS: SQS (FIFO for the
per-session order) plays the stream, and DynamoDB the results."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, cast

import redis

from supplychain.orchestrator.application.claims import Claim
from supplychain.orchestrator.application.jobs import Delivery, Job

MAX_STREAM_LENGTH = 10_000  # approximate trim: the stream is a queue, not an archive
RESULT_TTL_SECONDS = 3600
RELEASED_IDLE_MS = 86_400_000  # longer than any reclaim idle time: a released entry is taken by the next poll


class ValkeyJobQueue:
    def __init__(self, client: redis.Redis, stream: str = "queue:questions", group: str = "workers") -> None:
        self._client = client
        self._stream = stream
        self._group = group
        try:
            client.xgroup_create(stream, group, id="0", mkstream=True)
        except redis.exceptions.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

    def publish(self, job: Job) -> str:
        fields = {"id": job.id, "session": job.session_id, "payload": json.dumps(dict(job.payload))}
        receipt = self._client.xadd(self._stream, fields, maxlen=MAX_STREAM_LENGTH, approximate=True)  # type: ignore[arg-type]
        return _text(receipt)

    def receive(self, consumer: str, count: int, block_ms: int) -> Sequence[Delivery]:
        reply = self._client.xreadgroup(
            self._group, consumer, {self._stream: ">"}, count=count, block=block_ms or None
        )
        streams = cast("Sequence[tuple[object, Sequence[Entry]]]", reply or [])
        return [d for _, entries in streams for d in _deliveries(entries)]

    def reclaim(self, consumer: str, min_idle_ms: int, count: int) -> Sequence[Delivery]:
        reply = self._client.xautoclaim(
            self._stream, self._group, consumer, min_idle_time=min_idle_ms, start_id="0-0", count=count
        )
        return list(_deliveries(cast("tuple[object, Sequence[Entry]]", reply)[1]))

    def touch(self, consumer: str, deliveries: Sequence[Delivery]) -> None:
        if deliveries:  # XCLAIM to the same owner with JUSTID: only the idle time changes
            self._client.xclaim(
                self._stream, self._group, consumer, 0, [d.receipt for d in deliveries], justid=True
            )

    def release(self, consumer: str, deliveries: Sequence[Delivery]) -> None:
        if deliveries:  # XCLAIM ... IDLE: the entry looks idle for a day, so the next XAUTOCLAIM takes it
            self._client.xclaim(
                self._stream,
                self._group,
                consumer,
                0,
                [d.receipt for d in deliveries],
                idle=RELEASED_IDLE_MS,
                justid=True,
            )

    def ack(self, delivery: Delivery) -> None:
        self._client.xack(self._stream, self._group, delivery.receipt)
        self._client.xdel(self._stream, delivery.receipt)  # the entry carries the caller's token

    def stored(self) -> int:
        return int(self._client.xlen(self._stream))


# KEYS: result, claim hash. ARGV: owner, token, now ms, result JSON, ttl s. The claim check and the write are
# one script: a worker whose lease lapsed, or whose session has a newer owner, stores nothing (P16).
FENCED_PUT = """
if (redis.call('HGET', KEYS[2], 'owner') or '') ~= ARGV[1] then return 0 end
if (redis.call('HGET', KEYS[2], 'token') or '') ~= ARGV[2] then return 0 end
if tonumber(redis.call('HGET', KEYS[2], 'expires_at') or '0') <= tonumber(ARGV[3]) then return 0 end
redis.call('SET', KEYS[1], ARGV[4], 'EX', ARGV[5])
return 1
"""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ValkeyResults:
    def __init__(
        self,
        client: redis.Redis,
        ttl_seconds: int = RESULT_TTL_SECONDS,
        prefix: str = "result",
        clock: Callable[[], datetime] = _utc_now,
        claims_prefix: str = "claim",
    ) -> None:
        self._client = client
        self._ttl = ttl_seconds
        self._prefix = prefix
        self._clock = clock
        self._claims_prefix = claims_prefix
        self._fenced_put = client.register_script(FENCED_PUT)

    def put(self, job_id: str, result: Mapping[str, Any], fence: Claim | None = None) -> bool:
        key, value = f"{self._prefix}:{job_id}", json.dumps(dict(result))
        if fence is None:
            self._client.set(key, value, ex=self._ttl)
            return True
        now_ms = int(self._clock().timestamp() * 1000)
        args: list[str | int] = [fence.owner, str(fence.token), now_ms, value, self._ttl]
        return bool(self._fenced_put(keys=[key, f"{self._claims_prefix}:{fence.resource}"], args=args))

    def get(self, job_id: str) -> dict[str, Any] | None:
        raw = self._client.get(f"{self._prefix}:{job_id}")
        return None if raw is None else dict(json.loads(cast("bytes", raw)))

    def failed(self, job_id: str) -> int:
        key = f"{self._prefix}:{job_id}:failures"
        count = int(self._client.incr(key))  # INCRBY on the wire
        self._client.expire(key, self._ttl)
        return count


Entry = tuple[object, Mapping[bytes, bytes]]


def _text(value: object) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


def _deliveries(entries: Sequence[Entry]) -> Sequence[Delivery]:
    out = []
    for receipt, fields in entries:
        f = {_text(k): _text(v) for k, v in fields.items()}
        out.append(Delivery(Job(f["id"], f["session"], json.loads(f["payload"])), _text(receipt)))
    return out
