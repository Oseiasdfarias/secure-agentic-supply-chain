# ADR 0028 — Task claims: one owner per session, writes fenced by a token

- **Status:** accepted · 2026-12-20 · backlog P16 · supersedes in part [ADR 0019](0019-async-execution-and-idempotency.md)

## Context
ADR 0019 runs one session's jobs in order inside one worker, and lists the gap: with several workers, two of them can take two jobs of one session and answer the same conversation at once. A reader of the first article asked the same question from the other side. When several agents share work, how does one know another is already on it, and what stops a worker that stalled from writing over the work of the one that replaced it?

## Options
- **SQS FIFO with `MessageGroupId = session`.** Right on AWS for ordering, but it says nothing about a worker that stalls past its visibility timeout and then writes.
- **Shard sessions to workers** (hash of the session id → one stream per worker). Strong order, but rebalancing when a worker dies is the hard part, and it is still not fenced.
- **A claim per session: a lease plus a fencing token.** Whoever runs a session's jobs holds the claim, renews it while working, and every write it makes carries the token. The token rises with every new owner, so a late write from an old owner is refused.

## Decision
- **`TaskClaims`** (`claim`, `renew`, `release`, `holds`, `done`, `last_done`) with a `Claim(resource, owner, token, expires_at)`. A claim is free, lapsed or already yours, or it returns None. The token rises by one with every new owner and never goes back. It is kept after `release`, so the next owner always gets a higher one.
- **Three adapters, one contract:** in memory (a lock), Valkey (one hash per resource, one Lua script per operation), DynamoDB (conditional `UpdateItem`, plus `put_fenced`: a `ConditionCheck` on the claim and the `Put` in one transaction).
- **The worker claims the session before its jobs** (`session:<id>`, lease 120 s). Without the claim it runs nothing of that session and **hands its jobs back** (`release`: `XCLAIM … IDLE`), so the next poll of any worker takes them once the owner is done, instead of waiting out the 10-minute reclaim time. If the owner dies, `XAUTOCLAIM` and the lapsed lease hand them on. A heartbeat renews the lease every 40 s while jobs run, so a slow answer keeps its session. Every result is stored **fenced by the claim**: in Valkey, one script checks the claim and writes the result. A refused write is not acknowledged, and the log says `job <id>: lost session <id>, result dropped`. At the end the worker records `done` (fenced, with the last job id) and releases.
- **Owner id = `hostname:pid:<random>`**, so a restarted process is a new owner and gets a new token. A restarted container keeps its hostname and often pid 1; the random part is what makes it new.

## Measured
`scripts/measure_claims_and_approvals.py` ([results](../research/2026-12-claims-approvals.md)), on every adapter:
- 1000 rounds of 8 threads taking one session at once: 0 rounds with two owners. Without a claim (read the owner, set it if empty, with a pause in between): 1000.
- 200 late writes from a worker whose lease lapsed after another took over: 0 accepted with the fence, 200 without.

## Consequences
- Several workers can share one queue. A session is answered by one of them at a time, in order.
- The claim's hash/item has no TTL, because the token must outlive every lease. One small key per session ever seen; production adds a cleanup of sessions idle for a long time.
- The orchestrator's Valkey user gains `(~claim:* +evalsha +script|load +hget +hset)` and a selector covering `result:*` and `claim:*` together for the fenced write.
- **The fence covers the result, not the side effects.** A stalled worker's agent run can still call the gateway's write tools before its fenced put is refused; those writes are deduplicated by the job id (ADR 0019), not by the token. The token does not reach the gateway.
- **Leases use each worker's clock** (`expires_at` is written and compared with the caller's time). Fencing does not depend on it: owner and token are checked, not the time. Mutual exclusion does: with clock skew larger than the lease margin, one worker can take a lease another still holds, and the fence then drops the stale result. The workers assume NTP-synchronized clocks; `redis.call('TIME')` inside the scripts would remove that assumption for Valkey.
- moto does not serialize conditional writes (measured: two winners in 11 runs of 40). The DynamoDB tests serialize them, as DynamoDB does for one item.

## On AWS
`infra/terraform/state.tf`: `task_claims` (PK `resource`, on demand, encrypted, point-in-time recovery, no TTL). Only the orchestrator's role reaches it (`infra/terraform/runtime.tf`: `GetItem`, `PutItem`, `UpdateItem`, `ConditionCheckItem`; no scan, no delete). With SQS FIFO in front, the message group keeps order and the claim keeps the writes honest. The two answer different failures.
