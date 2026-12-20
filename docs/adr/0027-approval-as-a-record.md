# ADR 0027 — An approval is a record: the decision and the write in one step

- **Status:** accepted · 2026-12-20 · backlog P15 · supersedes in part [ADR 0018](0018-human-approval-of-writes.md)

## Context
ADR 0018 holds every write the agent asks for until a person approves it. The decision was a `SET NX` in Valkey, and the order was written in a second step; if that write failed, `undecide` put the action back for a person. Three questions from readers of the first article showed what that design leaves open:

1. **A crash between the two steps.** `undecide` runs only when the process is alive to run it. A process that dies between the decision and the order leaves a record that says approved and no order. Nobody is told; the supervisor sees nothing pending.
2. **What exactly was approved.** The supervisor saw the SKU and the quantity the agent asked for. Nothing proved that the arguments written were the ones shown, and nothing showed the facts the request was based on.
3. **A later run.** A pending action lived 24 h and then vanished, decided or not. A run the next day could not ask "did my reorder go through?", so it guessed, or asked again.

## Options
- **Keep two steps, add a reconciler** that finds decided records without orders. It repairs after the fact, and the window stays open.
- **An outbox:** store the decision and an "order to write" event together, and a relay writes the order. Correct, but one more moving part for a write that is a single row.
- **One atomic step that stores the decision and the order together.** Each store has a primitive for it: a lock (memory), one Lua script (Valkey), one `TransactWriteItems` (DynamoDB).

## Decision
- **`ApprovalLedger` replaces `PendingActions` and the reorder log.** `request(record)`, `get`, `pending`, `decide(id, decision, by, at, order)` and `orders`. `decide` is atomic: it returns True only if the record was pending, unexpired and intact, and then the decision and the order (on approve) are stored together. Otherwise nothing is stored. There is no `undecide`.
- **The record is bound to its arguments.** `ApprovalRecord` keeps `args_hash = sha256(kind, payload)` (canonical JSON) taken at request time. `decide` refuses a record whose payload no longer matches its hash (`IntegrityError`, HTTP 409 "approved arguments changed").
- **Evidence from the gateway, not from the model.** At request time the gateway reads stock, reorder point and supplier from its own repository and stores them with the record. The panel shows them next to Approve and Reject.
- **A decided record is kept for a year** (`RECORD_RETENTION`), so it outlives its 24 h action.
- **A read-only tool, `approvals___get_status`.** A later run asks for the status of an approval *it* requested: status, when and by whom, whether the order exists, and the hash of what was approved. Another caller's id answers exactly like an unknown id. The tool cannot approve, and no approve tool exists.
- **Compare-and-set in each adapter.** The Valkey script stores the decision only if the record is still byte for byte the one Python checked; the DynamoDB condition checks the hash *and* the payload. A record changed between the check and the write is not decided.

## Measured
`scripts/measure_claims_and_approvals.py` ([results](../research/2026-12-claims-approvals.md)): 500 crashes injected between the decision and the order. The two-step flow leaves 500 records approved without an order. `ledger.decide` leaves 0, on the in-memory, Valkey (fakeredis, the script runs) and DynamoDB (moto) adapters.

## Consequences
- The supervisor's "approve" and the order are one fact. A failure leaves the record pending, and pressing Approve again works.
- `undecide`, its test and the `DEL` on `approval:*` in the gateway's ACL are gone. The gateway now needs `+rpush +lrange +evalsha +script|load`, in their own `~approval:*` selector so they never reach `pii:*`.
- Locally, Valkey runs without persistence, so the year of retention holds only while the container lives. The durable store is DynamoDB.
- The pending list on DynamoDB is a `Scan` with a filter: fine for a queue of dozens. Production adds a GSI on `status` and moves to `Query`.

## On AWS
`infra/terraform/state.tf`: `approvals` (TTL on `expires_at`: the action's expiry while pending, a year once decided) and `reorder_requests` (PK `approval_id`, the order's idempotency key), both on demand, encrypted, with point-in-time recovery. Each runtime has its own role (`infra/terraform/runtime.tf`), and only the **tools-gateway's** gets `GetItem`, `PutItem`, `UpdateItem`, `Scan`, `ConditionCheckItem` on these tables, with no delete: the orchestrator and the agent runtimes cannot mark an approval approved or write an order, on AWS as on Valkey. A transaction DynamoDB cancels for a concurrent one (`TransactionConflict`) is retried three times and then raised as an error; only a failed condition reads as "decided, expired or changed". The runtimes reach DynamoDB through a gateway endpoint (`policy/network-aws.yaml`).
