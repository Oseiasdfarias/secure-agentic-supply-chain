# M10 · 16 — One owner per session: claims with a fencing token

- **Date:** 2026-12-20
- **Commits:** `feat(orchestrator): task claims with a lease and a fencing token`, `feat(worker): one owner per session, results fenced by the claim token`, `feat(iac): DynamoDB tables for approvals, orders and task claims`
- **Lab challenge:** F (reliability)

## Context
ADR 0019 listed the gap: two workers can take two jobs of one session. A reader asked the general form: how do agents sharing work know another one is already on it?

## What was built
- `TaskClaims` and three adapters (memory, Valkey Lua, DynamoDB conditional writes with `put_fenced`).
- The worker claims `session:<id>`, renews it with a heartbeat, stores results fenced by the claim, records `done`, and releases.
- Terraform: `approvals`, `reorder_requests`, `task_claims`; a DynamoDB gateway endpoint; the runtime role's statement for the three tables.

## Decisions
[ADR 0028](../../adr/0028-task-claims-and-fencing.md).

## Problems and fixes
- **The plan renewed the lease only between jobs.** One agent run longer than 120 s would then lose its own session. Its result would be dropped and left unacknowledged. Since a dropped result is not counted as a failure, the job would loop forever. A heartbeat thread now renews every 40 s while jobs run (`test_a_job_longer_than_the_lease_keeps_its_session`).
- **The runtimes had no route to DynamoDB.** They live in private subnets with no NAT. The plan's tables were unreachable until a gateway endpoint and its egress rule were added, both pinned by the IaC tests.
- **TTL on the claims table would be wrong.** The token must outlive every lease. Only `approvals` expires.
- **A fenced write touches two key families.** The Valkey ACL needs one selector with both `result:*` and `claim:*`, because a command must be allowed whole by one selector.

## Verification
- `services/orchestrator/tests/contract/test_task_claims_contract.py`: 7 cases × 3 adapters.
- `tests/unit/test_worker_claims.py`: no overlap between two workers on one session, a lapsed owner's result dropped, sessions still parallel, a long job keeps its session.
- `tests/attacks/test_iac_policy.py`: tables encrypted with PITR, TTL only on approvals, five DynamoDB actions on three ARNs, no delete. `terraform validate`: valid.
- [Measured](../../research/2026-12-claims-approvals.md): 1000 rounds of 8 threads, 0 with two owners; 200 late writes, 0 accepted.

## For the docs site
"Decisions → Reliability". The "aha": a lease alone is not enough. The fence on the write is what stops the worker that wakes up late.

## Next
SQS FIFO in front on AWS, and a cleanup of claims for sessions idle for months.
