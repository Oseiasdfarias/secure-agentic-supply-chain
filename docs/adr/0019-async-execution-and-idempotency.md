# ADR 0019 — Idempotent writes, and an optional queue worker: why not Lambda

- **Status:** accepted · 2026-12-17 · backlog P12 · superseded in part by [ADR 0028](0028-task-claims-and-fencing.md): several workers now share a queue with one owner per session

## Context
Every call was synchronous: the panel waited for the whole agent loop, and `request_reorder` had no idempotency key. Nothing re-sent a message, so duplicates never showed. Any queue (delivery is *at-least-once*), any retry (P06) or any impatient user pressing "send" twice would show them. Since P04 a write first becomes a pending action, so a duplicate means two pending reorders for one question. A tired supervisor could approve both.

In a technical interview for an AI architect role, the proposed design was **API → SQS → Lambda running the agent → DynamoDB for state, Redis for session ids**. This ADR answers that design point by point, with code where the code exists.

## Decision 1 — An idempotency key on every write, end to end
- **The key comes from the question, not from the model.** The orchestrator takes a `request_key` per question: the job id in async mode, or a random one per HTTP call. It sends the key to the gateway as an `Idempotency-Key` header on every MCP call of that question. The model never sees or chooses it, so a prompt injection cannot forge it.
- **The gateway claims the key before it writes.** `IdempotencyStore.claim(key, value)` is a `SET NX EX` (7 days) in Valkey, under `idem:sha256(requested_by, request_key, "reorder", sku, qty)`. Hashing in the caller means one user's key can never collide with another's. The first call stores a pending action. A repeat gets the same approval id back, marked `replayed`. If storing fails, the claim is released, so a failed write can be retried.
- **Three layers, each covering a different duplicate:**
  1. the idempotency key catches the same question re-run (queue redelivery, retry);
  2. the approval (ADR 0018) catches a write the person did not want;
  3. the decision's `SET NX` makes one approval run the order exactly once.

  The approval id then becomes the downstream write's idempotency key.
- **Least privilege kept.** The gateway's Valkey user gains `DEL` only on `idem:*`, through an ACL selector. A test proves it still cannot delete `pii:*`.

## Decision 2 — An optional async mode: Valkey Streams and a worker
- `python -m supplychain.orchestrator.worker` (`make run-worker`) reads the stream `queue:questions` with the consumer group `workers`. It runs the same answer pipeline as the HTTP app, and keeps each result for an hour under `result:<job id>`.
- **"Done" means the result exists.** A redelivered job whose result is already stored is acked without running. A job that fails with a retryable error (the model or a security layer is down) is left unacked. After ten minutes `XAUTOCLAIM` hands it to another consumer. Refusals (invalid prompt, PII blocked, forbidden, expired token) are answers, stored and acked.
- **A poison message cannot block its session.** Failures are counted per job (`INCR` on `result:<id>:failures`), not per delivery: a job redelivered while it waits behind a failing one never ran and is not charged. After 5 failures the job gets the result "could not answer; please ask again" and is acked. This plays the role of an SQS dead-letter queue, and the error log keeps the cause.
- **The token does not outlive the job.** A done entry is acked and deleted (`XACK` + `XDEL`), so the caller's token stays in the stream only while the job waits or runs. In production the queue would carry a reference, and the worker would get a short-lived token through token exchange.
- **Per-session order.** One worker runs the jobs of one session serially, in stream order, and different sessions in parallel (4 threads). If a session's job fails, the rest of that session's batch waits, so a later question never overtakes an earlier one.
- **The token travels with the job and is verified when the job runs.** A job that waited past the token's expiry is answered "sign in again". It is never run with stale rights.
- **Not wired to the panel yet.** The panel's async channel (publish, then follow the result) arrives with streaming in P07. The worker side is complete and tested; Valkey Streams stands in for SQS locally.

## Why not Lambda for the agent loop
| Concern | Lambda | AgentCore Runtime (this project's target) | ECS / Fargate worker |
|---|---|---|---|
| Duration | 15 min hard limit; a long tool loop or a slow approval wait is cut off mid-turn | sessions up to 8 h, built for agent loops | unlimited |
| Streaming tokens to the user | possible from a function URL, not when Lambda is triggered by SQS; then the user waits for the whole answer | streaming endpoint | streaming from the worker over SSE or WebSocket |
| Session state between turns | stateless; every turn reloads memory from DynamoDB | session-scoped microVM per session, memory service | in-process caches allowed |
| Isolation between users | shared execution environments across invocations | one microVM per session | per task, by design |
| Cold start with a model client, Presidio, spaCy | seconds, on every scale-out | managed | warm, long-lived |
| Cost profile | per ms of a loop that mostly waits on the model | per session | per vCPU-hour, cheap when busy |

Lambda remains the right tool **around** the agent: an SQS-triggered function that validates, enriches and enqueues, or one that reacts to a DynamoDB stream. The loop itself belongs to a runtime built for long, stateful, streamed sessions.

## The interview design, point by point
- **API → SQS.** Yes for long or bursty work. Use **SQS FIFO with `MessageGroupId = session id`** to keep one session in order. Here the local equivalent is the per-session serial execution above. Across *several* workers, Valkey Streams alone does not keep that order: two workers can take two jobs of one session. Production needs either FIFO message groups or sharding sessions to workers (hash of the session id → one stream per shard). This is a known limit of the local version.
- **Lambda runs the agent.** Not for the loop, for the reasons in the table.
- **DynamoDB for state.** Fine for results and conversation memory, with a TTL and a conditional write (`attribute_not_exists`), which is the same `SET NX` as here.
- **Redis for session ids.** Useful as a cache. Not as the only record of anything that must survive: here Valkey holds the PII vault and pending actions with persistence on, and that is a deliberate local choice (ADR 0006).
- **Missing from the design:** idempotency keys, a dead-letter queue (here: the pending entries list, readable with `XPENDING`), and how the answer gets back to the user (SSE, a WebSocket, or polling the result).

## Consequences
- A question re-run for any reason creates at most one pending reorder.
- An async deployment needs no new code in the agent or the tools, only a producer (the BFF, P07) and `make run-worker`.
- Cost of being wrong: the 7-day key TTL bounds memory, but a client that reuses one key for different questions with the same SKU and quantity within 7 days gets the first approval id back. That is acceptable, because the key is generated per question and never by the user.
