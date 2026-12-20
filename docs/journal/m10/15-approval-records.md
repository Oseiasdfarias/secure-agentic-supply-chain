# M10 · 15 — An approval is a record: the decision and the order in one step

- **Date:** 2026-12-20
- **Commits:** `feat(domain): approval record bound to a hash of the approved arguments` … `feat(gateway): read-only approval status tool for later runs`
- **Lab challenge:** D (agency) and F (reliability)

## Context
Three readers of the first Builder Center article asked about the approval step. What if the process dies between the decision and the order? How do we know the order is the one the supervisor saw? Can a later run find out what was decided? The code answered all three badly: two steps with an `undecide` that only a live process runs, no binding between the decision and the arguments, and a record that vanished after 24 h.

## What was built
- `ApprovalRecord` in the domain: the action, `args_hash`, the gateway's evidence, status, who and when.
- `ApprovalLedger` with three adapters: memory (a lock), Valkey (one Lua script, compare-and-set on the whole record), DynamoDB (one `TransactWriteItems`).
- Evidence in the panel: stock, reorder point and supplier, read by the gateway when the request came in.
- `approvals___get_status`, read-only, for the caller's own approvals.

## Decisions
[ADR 0027](../../adr/0027-approval-as-a-record.md).

## Problems and fixes
- **No Valkey and no Docker** (14 GB free on the disk). fakeredis with Lua runs the real script on every `make check`; the real Valkey stays behind `make integration`.
- **Comparing the hash in Lua was not enough.** Lua has no SHA-256, and the stored hash does not change when someone swaps the payload. The script now compares the whole record it was given with the one stored.
- **moto let two threads approve.** Eight threads, two winners, sometimes. A loop with moto alone, without project code, gave 11 runs out of 40 with two winners: moto checks conditions without a lock. The contract serializes moto's transactions, as DynamoDB serializes writes to one item.
- **A threat-table test looked for "approv" in tool names**, to prove no approve tool exists. The new read-only tool contains "approvals". The test now looks for "approve" and "decide".

## Verification
- `services/tools-gateway/tests/contract/test_approval_ledger_contract.py`: 11 cases × 3 adapters, including 8 threads with one decision, a tampered record, and a record outliving its action by a year.
- `tests/adapters/test_valkey_ledger.py`: a record swapped after the check is not decided. Removing the compare line makes it fail.
- `tests/attacks/test_threat_table.py::test_a_later_run_reads_the_decision_instead_of_guessing`.
- [Measured](../../research/2026-12-claims-approvals.md): 500 injected crashes, 500 stranded approvals before, 0 after.

## For the docs site
"Decisions → Tools and identity". The "aha": `undecide` was a recovery step that only a live process can take.

## Next
Wire `approval_store=dynamodb` with the deploy; a GSI on status for the pending list.
