# M9 · 04 — Can the audit trail link an event back to the person?

- **Date:** 2026-12-01
- **Lab challenge:** —

## Context
After erasure shipped, a reader asked whether a request ID in a trace could still link an event to the customer, and suggested keeping the CPF-derived HMAC inside the vault. This step checks both against the code.

## Findings
- **Erasure and reveal audit lines** hold the OAuth client (`supervisor-client`, a persona, not a person), the action, the pseudonym *type* and counts. No CPF, no HMAC, no browser session id, no agent session id, no token number such as `CPF_1`. Locked in by tests.
- **The receipt** is 12 random bytes, not a hash of the CPF: two erasures of the same CPF give unrelated receipts, so a receipt can't be recomputed from a CPF.
- **The security trace** (`TraceEvent`) has three fields: layer, action, a type/rule/count. No id.
- **Orchestrator and gateway logs** record no session or actor id (the only session mention is "dropped one session").
- **The HMAC** lives in the vault adapter and never reaches a log line.

## What remains linkable (and why it is accepted)
- **Inside memory**, events are keyed by `(actor_id, session_id)` and long-term records by actor. A recalled turn can still contain the orphaned `<CPF_1>`, so everything about "that customer" stays *groupable* under one meaningless token. Nobody can say who it is, but it is not anonymous in the Art. 12 sense until the memory TTL expires or the text has no quasi-identifiers (name fragments, order numbers).
- **The AgentCore runtime logs the agent session id.** It is random per browser session, not per person, and not tied to a CPF, but it is one more handle that groups one visitor's events.

## Not done
- Retention period for audit events, and a pseudonymized customer reference in them from the start: the audit holds no customer reference today, so the question does not arise yet. If reveals ever record *which* token, that reference must be keyed per actor and erased with the mapping.

## Verification
`services/bff/tests/unit/test_use_cases.py`: three new tests (no session id or token number in the audit after an erasure and a failed reveal; receipts of repeated erasures are unrelated; no digest or HMAC in the audit). `make check` passes.
