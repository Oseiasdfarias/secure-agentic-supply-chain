"""JobQueue on a Valkey Stream with one consumer group, and Results as keys with a TTL (P12, ADR 0019).

XADD publishes; XREADGROUP delivers each entry to one consumer, where it stays pending until XACK;
XAUTOCLAIM hands entries a dead or stuck consumer left pending to another one. On AWS: SQS (FIFO for the
per-session order) plays the stream, and DynamoDB the results."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any, cast

import redis

from supplychain.orchestrator.application.jobs import Delivery, Job

MAX_STREAM_LENGTH = 10_000  # approximate trim: the stream is a queue, not an archive
RESULT_TTL_SECONDS = 3600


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

    def ack(self, delivery: Delivery) -> None:
        self._client.xack(self._stream, self._group, delivery.receipt)
        self._client.xdel(self._stream, delivery.receipt)  # the entry carries the caller's token

    def stored(self) -> int:
        return int(self._client.xlen(self._stream))


class ValkeyResults:
    def __init__(
        self, client: redis.Redis, ttl_seconds: int = RESULT_TTL_SECONDS, prefix: str = "result"
    ) -> None:
        self._client = client
        self._ttl = ttl_seconds
        self._prefix = prefix

    def put(self, job_id: str, result: Mapping[str, Any]) -> None:
        self._client.set(f"{self._prefix}:{job_id}", json.dumps(dict(result)), ex=self._ttl)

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
