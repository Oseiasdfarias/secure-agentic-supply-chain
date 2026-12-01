# M9 · 05 — Erasure cleans the memory too

- **Date:** 2026-12-01
- **Lab challenge:** E (memory)

## Context
M9 · 04 found that after an erasure the audit and the traces are clean, but an orphaned `<CPF_1>` still groups every memory turn and record that mentions it. That is pseudonymous data, not anonymous. This step makes the erasure forget those items.

## What was built
- `PseudonymEraser.lookup`: the actor's token for a CPF, without creating one (both vaults, with contract tests).
- `MemoryStore.purge_token`: SQLite adapter and fake; `PurgeMemory` use case (write scope, actor and token validated).
- The orchestrator answers `{"purge": {"actor", "token"}}` on `/invocations`.
- The BFF's `EraseSubject` runs, per actor: lookup → purge memory → delete mapping. The answer gains `memory_removed`.
- ADR 0012 amended; site (English and Portuguese), README and `run-locally` updated.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Purge memory **before** deleting the mapping | Delete first, purge after | If the purge fails after the mapping is gone, the token can no longer be found, so memory can never be cleaned. This order fails with the vault intact and the retry works. |
| A `purge` payload on `/invocations` | A new route; the BFF reaching the SQLite file | AgentCore Runtime has only `/invocations` and `/ping`, so a new route would not deploy. The BFF has no business near the memory volume. |
| `instr()` to match the token | `LIKE '%<CPF_1>%'` | `_` is a LIKE wildcard, so `<CPF_1>` would also match `<CPFX1>`; and `<CPF_1>` must not match `<CPF_12>` (the closing `>` prevents it). |
| Fail with 503 when the memory is down | Erase the mapping anyway and report the leftover | Half an erasure that cannot be retried is worse than none. |

## Problems and fixes
- The first draft made `erase()` return the token. That would have deleted the mapping before the memory was cleaned, so a separate `lookup` was added and the order was fixed.
- The test fake of a broken vault had no `lookup`, so an expected 503 became a 500: the fake was updated, which is a reminder that the port grew.

## Verification
`make check` passes (621 tests). New tests: `lookup` contract (no number consumed, any surface form, nothing after erasure); SQLite purge (own actor only, `<CPF_12>` and `<CPFX1>` untouched, idempotent); the orchestrator route (supervisor works, read-only persona and wildcard-like requests refused, nothing deleted); the BFF (memory purged before each mapping is deleted, supervisor's token used, failure leaves the vault intact and a retry succeeds, 503 without echo).

## Known limits
- Logs keep orphaned tokens; quasi-identifiers the detector missed are not found by a token search.
- The extraction worker may write one record after a purge (it reads turns that were already fetched); a second erasure of the same CPF or the TTL removes it.
- On AWS the purge maps to AgentCore Memory delete calls, which are not written yet (the same pending adapter as the memory store).
