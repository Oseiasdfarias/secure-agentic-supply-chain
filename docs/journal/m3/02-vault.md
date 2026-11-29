# M3 · 02 — The pseudonym vault: Valkey, AES-GCM, HMAC, TTL and ACL

- **Date:** 2026-11-29
- **Commits:** `9ea486d..62f7cd4`
- **Lab challenge:** — (the design's own extension)

## Context
Pseudonyms must be reversible, but only for the right party, only for a while, and never readable by the component that talks to the LLM.

## What was built
- **`InMemoryVault`** for tests and demos, and **`ValkeyVault`** with the same contract. The contract is proven by one suite run on both.
- **A `valkey` service in compose:**
  - `valkey/valkey:8-alpine`;
  - no persistence;
  - bound to 127.0.0.1;
  - read-only filesystem, `cap_drop: ALL`, `no-new-privileges`.
- **`scripts/init-env.sh`** generates:
  - the Valkey passwords and the 32-byte HMAC and AES keys;
  - an ACL file with **SHA-256 password hashes** (`infra/valkey/users.acl`, git-ignored).

## How it works
```
pii:{actor}:fwd:{HMAC(type|value)} → <CPF_1>       lookup without ever using the value as a key
pii:{actor}:rev:<CPF_1>            → nonce‖AES-GCM(value, aad = actor|<CPF_1>)
pii:{actor}:seq:CPF                → 1, 2, 3…      token numbers
```
- `SET NX` on `fwd` means that two concurrent requests for the same value get one token.
- Every use refreshes the TTL.
- **ACL:**
  - the `orchestrator` user has `%RW~…fwd…`, `%RW~…seq…` and **`%W~…rev…`**: it can store, but never read back;
  - the `gateway` user has `~pii:*`;
  - the `default` user is off.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| Valkey (BSD, Redis-compatible) | Redis, SQLite | TTL and per-command ACL with key selectors. ElastiCache has a Valkey engine. |
| AES-GCM with aad = actor\|token | Plain AES | A ciphertext copied under another actor fails to decrypt (tested). |
| HMAC lookup key | Hash only / value in key | No value ever appears in a key name, and the keyed hash resists dictionary attacks. |
| No persistence locally | AOF (the original design) | No copies outlive the TTL. That closes the LGPD caveat raised in an earlier review. |
| `ValkeyVault.connect(ValkeyVaultSettings)` | A 6-argument factory | Parameter object; its repr hides the secrets. |

## Problems and fixes
- **Valkey ACL files reject comments.** The template keeps them, and they are stripped when rendering.
- **redis-py's `incr` sends `INCRBY`**, so the ACL allows `+incrby`.
- **An existing `.env` lacked the new keys**, and `init-env.sh` did nothing. It now appends keys introduced in `.env.example`, without overwriting values.

## Verification
These tests run against the real Valkey 8.1:
- the contract suite (round trip, stable per actor, isolated between actors, numbering, garbage, TTL);
- values are encrypted at rest;
- tampering with the aad is refused;
- **the orchestrator gets `NoPermissionError` reading `rev`**;
- the default user is disabled.

## For the docs site
- The key layout diagram, and the ACL matrix as a table: who may read and who may write each key family.

## Next
The two boundaries that use it (entry 03).
