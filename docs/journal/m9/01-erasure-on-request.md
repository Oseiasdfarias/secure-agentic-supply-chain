# M9 · 01 — Erasure on request

- **Date:** 2026-11-30
- **Commits:** see `git log --grep erasure`
- **Lab challenge:** —

## Context
After the project was published, a reader asked how pseudonym mappings are handled when a customer asks for deletion under the LGPD. The honest answer was "they expire after 30 days". That covers retention, but not the data subject's right to erasure (Art. 18, VI).

## What was built
- `PseudonymEraser` port and `erase()` in both vaults (in-memory and Valkey).
- `security.pii.canonical`: one canonical form per CPF.
- `EraseSubject` use case and `POST /api/erasures` in the BFF.
- A new Valkey ACL user, `eraser`, and its secret.
- [ADR 0012](../../adr/0012-erasure-on-request.md).

## How it works
1. A supervisor sends a CPF. The BFF checks the persona's token for `supplychain/write`, then the CPF's check digits.
2. The CPF is put into its canonical form, and for each actor the vault computes `HMAC(CPF|value)`, which is the lookup key's name.
3. If there is a token, `DEL rev fwd` removes the encrypted value and the lookup in one command.
4. Every `<CPF_n>` left in memory, logs and traces is now an orphan. The counter is untouched, so the number is never reused.
5. The audit log gets a receipt, the client and the count, never the CPF.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Delete the mapping, keep the orphaned tokens | Rewrite memory, logs and traces | One atomic operation, and it also covers copies we don't know about. |
| A canonical CPF before the HMAC | Erase a few common spellings | Spellings are open-ended (spaces, full-width digits). One key per person is the only complete answer. |
| A dedicated `eraser` Valkey user | Give `bff` `+del` | Reveal stays read-only; erasure can delete but never read a value. |
| Erase for every configured actor | Only the caller's actor | Tokens are actor-scoped, and the person's right covers all of them. |
| Receipt and count in the answer | Echo the CPF | The response and the log never carry the CPF. |

## Problems and fixes
- **Several tokens for one CPF.** The vault's HMAC was taken over the raw text, so `529.982.247-25` and `52998224725` were different keys. Found while designing the erasure; fixed with the canonical form, tested on four spellings.
- **A test expected `NoPermissionError` from `eraser.tokenize`.** The vault wraps every Redis error in `SecurityLayerUnavailableError` (fail closed), so the test now expects that.

## Verification
- Contract tests on both vaults: `test_cpf_surface_forms_share_one_token` (4 spellings), `test_erase_unlinks_the_token_and_its_number_is_never_reused`, `test_erasing_an_unknown_value_is_false`.
- Valkey ACL (integration): `test_eraser_can_delete_but_never_read_or_write_values`, `test_bff_reveal_user_cannot_delete`.
- BFF: 5 use-case tests (all actors, analyst refused, invalid CPF never reaches the vault, audit without the CPF, identity down) and 6 HTTP tests (receipt, 401/403, 400 without echo, 503, rate limit, route absent when not configured).
- `make check`: lint, mypy, import contracts and 599 tests pass. `RUN_INTEGRATION=1 pytest -m integration` on the vault: 18 passed.

## Files
- `packages/security/src/supplychain/security/pii/canonical.py`: the canonical form.
- `packages/security/src/supplychain/security/pii/{ports,vaults,valkey_vault}.py`: the port and `erase()`.
- `services/bff/src/supplychain/bff/application/use_cases.py`: `EraseSubject`.
- `services/bff/src/supplychain/bff/adapters/http_api.py`: the route and its rate limit.
- `infra/valkey/users.acl.template`, `scripts/init-env.sh`, `compose.yaml`, `.env.example`: the `eraser` user.

## For the docs site
"Delete the link, not the copies": a before/after of the vault keys, with the orphaned `<CPF_3>` still sitting in memory, pointing at nothing.

## Next
- Erasing a whole subject: look up the customer by CPF and erase every identifier.
- Canonical forms for phone, CNPJ and e-mail.
- A button in the panel for the supervisor.
