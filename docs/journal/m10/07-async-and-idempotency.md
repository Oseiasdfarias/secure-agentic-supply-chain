# M10 · 07 — Writes are idempotent, and questions can go through a queue (backlog P12)

- **Date:** 2026-12-17
- **Commits:** f86351f, b216581, 5275bc0
- **Lab challenge:** —

## Context
Every call was synchronous and no write had an idempotency key. Any redelivery, retry or double click would create a second pending reorder. An interview question also asked for "API → SQS → Lambda → DynamoDB". The decision, with the answer to "why not Lambda?", is in [ADR 0019](../../adr/0019-async-execution-and-idempotency.md).

## What was built
- **Security package:** `IdempotencyStore` (`claim`, `forget`), with an in-memory store and a Valkey store (`SET NX EX`, 7 days, `idem:` prefix). One contract test covers both.
- **Gateway:**
  - `RequestReorder` claims `sha256(requested_by, request_key, "reorder", sku, qty)` before storing the pending action;
  - a repeat returns the same approval id with `replayed: true`;
  - if storing fails, the claim is released.
  - The MCP tool reads the `Idempotency-Key` header (validated by a regex).
  - The gateway's Valkey user may `DEL` only `idem:*`.
- **Orchestrator:**
  - `AgentContext.request_key` is sent as `Idempotency-Key` on every MCP call;
  - `AnswerQuestion` generates one per question when none is given.
- **Queue worker:**
  - `application/jobs.py` holds `Job`, `Delivery`, the `JobQueue` and `Results` ports, and `Worker.run_once`;
  - adapters: in memory, and Valkey Streams (`XADD`, `XREADGROUP`, `XAUTOCLAIM`, `XACK`) plus `ValkeyResults`;
  - `worker.py` turns a job into an answer, or a refusal stored as an answer, and lets retryable errors propagate;
  - the answer pipeline builder is shared with the HTTP app;
  - started with `make run-worker`.

## Tests
- `tests/test_redelivery.py`: a model that always reorders runs the same question twice against the real gateway, and exactly one pending action exists.
- `test_worker.py`:
  - a redelivered job is skipped;
  - a failing job stays unacked and is reclaimed;
  - one session runs in order while two sessions run in parallel.
- `test_job_handler.py`:
  - the job id is the request key;
  - an expired token gives "sign in again" without calling the agent;
  - an empty prompt is a stored refusal;
  - an agent failure propagates.
- Contract tests for both queues and both idempotency stores, run against the real Valkey with `RUN_INTEGRATION=1`.
- An integration test checks that the gateway may delete `idem:*` but not `pii:*`.
- Smoke test: a job published to the live stream came back as `{"error": "sign in again"}` under `result:<id>`.

## Problems and fixes
- **redis-py read timeout.** redis-py reads with a 5 s socket timeout by default, so a 5 s blocking `XREADGROUP` timed out. The worker's client now uses a socket timeout longer than the block.
- **Code review, two findings, both fixed with a test that failed first.**
  - A job that always failed was reclaimed forever and blocked its session. It is now given up after 5 failures, with an error stored as its result.
  - A done stream entry kept the caller's token until trimming. It is now deleted on ack.
  - The first fix counted deliveries, and the test caught the flaw: the job waiting behind the poison one was redelivered too, and was abandoned without ever running. Failures are now counted per job instead.
- **`INCR` is `INCRBY` on the wire.** redis-py's `incr()` sends `INCRBY`, so the ACL selector must allow `+incrby`.
- **Too broad a `DEL`.** The first ACL gave the gateway `+del` on every key it can reach. It is now scoped to `idem:*` with an ACL selector.

## What I would say in an interview
- Idempotency is needed even without a queue: retries and double clicks are enough. The key must come from the request, never from the model.
- At-least-once delivery plus an idempotent consumer gives effectively-once. The "done" marker must be the stored result, not the ack.
- Lambda fits around the agent, not as the agent loop: 15 minutes, no streaming behind SQS, stateless turns.
- Per-session order across workers needs SQS FIFO message groups or sharding. One worker alone keeps it locally.
