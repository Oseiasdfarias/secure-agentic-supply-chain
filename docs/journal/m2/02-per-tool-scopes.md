# M2 · 02 — Per-tool scopes, token forwarding and the first write tool

- **Date:** 2026-11-29
- **Commits:** `8496692..` (gateway auth, orchestrator auth, docs)
- **Lab challenge:** B (+ OWASP "excessive agency")

## Context
Authentication alone does not stop an LLM from doing too much. If the agent can call a write tool, a prompt (or a poisoned document) can make it do so. The rule here is that the agent can never do more than **the caller** is allowed to.

## What was built
- **Gateway:**
  - The MCP SDK's bearer auth is plugged into our verifier (`McpTokenVerifier`), with `supplychain/read` required server-wide.
  - Every tool is wrapped by `@requires_scope(READ)`.
  - The new **write tool** `inventory___request_reorder(sku, qty)` is wrapped by `@requires_scope(WRITE)`. It records a `ReorderRequest`, a new domain entity, through a `ReorderLog` port with an in-memory adapter.
  - `requested_by` comes from the token, never from the model.
  - The gateway runs in Docker Compose as a non-root user on a read-only filesystem, on port 8101 bound to 127.0.0.1.
- **Orchestrator:**
  - `BearerAuthMiddleware`, a pure ASGI middleware, answers 401 for a missing or invalid token and 403 without READ. `/ping` stays open, as the AgentCore health check needs.
  - `AnswerQuestion(prompt, caller, credentials)` authorizes again (defence in depth).
  - `StrandsChatAgent` forwards the caller's token to the gateway (`MCPClient(headers=...)`).
- `scripts/ask.sh` and `make ask PERSONA=... Q=...` get a token and build the JSON safely (this fixes the M1 quoting minor).

## How it works
```
persona ─(client credentials)→ Keycloak → JWT
persona ─(Bearer JWT)→ orchestrator: middleware verifies (401/403) → AnswerQuestion authorizes READ
   → Strands agent → MCP client with the SAME token → gateway: SDK bearer auth (401/403)
   → @requires_scope on the tool → use case
```

## Decisions
See [ADR 0005](../../adr/0005-oauth2-jwt-and-per-tool-scopes.md). In short:
- the token is checked at both hops;
- scopes are checked per tool, with a decorator;
- the caller's identity is taken from the token;
- DNS-rebinding protection is configured separately from the bind address.

## Problems and fixes
- **Port 8001 was taken** by another local container (`otensor-dynamodb`), so the gateway port moved to **8101** everywhere.
- **The SDK answers 403 before our decorator** for a token without READ (the server-wide `required_scopes`). The test was adjusted, and the result is two layers instead of one.
- **Auth runs before the Host check.** A DNS-rebinding test with an *invalid* token gets 401 first, so the test uses a valid token and expects 421.
- **The SDK deprecation `validate_token_resource`:** it is set explicitly to `False` with the reason (no `aud` in M2M tokens).

## Verification
- **Unit tests:** `RequestReorder` (bounds, unknown SKU, identity).
- **Gateway over real HTTP** with a fake verifier:
  - no token → 401;
  - forged → 401;
  - no READ → 403;
  - read tools work for both personas;
  - **the analyst cannot reorder**, and nothing is recorded;
  - the supervisor's reorder is recorded as `supervisor-client`, even when the model passes `requested_by="someone-else"`;
  - an evil Host header → 421.
- **Orchestrator:**
  - `/ping` is open;
  - 401/403;
  - `Authorization` header variants (`bearer`, extra spaces, `Basic`, two tokens, empty);
  - the agent receives the caller's own token;
  - **the token never appears in the logs**.
- **Live**, with the real Keycloak and the gateway container:
  - analyst read OK, analyst write forbidden, supervisor write recorded;
  - no token 401, evil Host 421;
  - zero tokens in the gateway logs.
- **Full end to end** (Keycloak + gateway container + orchestrator + `qwen2.5:3b`): 7 integration tests passed. The model's own answers:
  - analyst: "*the required scope 'supplychain/write' is missing to request a reorder*";
  - supervisor: "*The request for a reorder of 50 units of SKU-0013 has been successfully placed*".

## Review fixes
An independent security review probed the live stack. Tokens forged in every common way, malformed headers, a session id reused by another persona and 70 KB headers were all rejected, and nothing returned a 500. It found no Critical issues. These were fixed, each one under a test that **failed first for the right reason**. Three tests first passed by accident and were rewritten until they failed against the old code.
- **The event loop blocked on a slow JWKS.** The verifier ran synchronously inside async code. A blackholed Keycloak froze every request, including `/ping`, for up to 5 seconds per token. It now runs in a worker thread (`anyio.to_thread`) at both hops. The tests count event-loop ticks *during* a slow verification.
- **A revoked key stayed trusted until restart.** PyJWT's per-key cache never expires. Now only the JWKS document is cached (5 minutes). A rotation test removes a key from the served JWKS and expects rejection; with the old cache it failed, as it should.
- **Junk could trigger JWKS fetches.** An offline pre-check rejects any header that is not `alg: RS256` with a `kid` (the test uses a JWKS endpoint that never answers).
- **An ID token would have been accepted.** It is refused now: only `typ: Bearer` or `token_use: access` tokens pass.
- **Secrets showed in `ps`.** `token.sh` and `ask.sh` pass secrets and tokens to curl on stdin (`-K -`). `.env` is parsed as data, never `source`d, and it is `chmod 600`.
- **WebSockets passed through the auth middleware.** They are refused with close code 1008.
- **Compose hardening:** the gateway has a healthcheck (an unauthenticated call must get 401), `cap_drop: ALL` and `no-new-privileges`. Keycloak is documented as dev-only.
- **ADR 0005 documents the known risks:** token passthrough without `aud` (token exchange planned for M7), the 5-minute key revocation window, and `start-dev`.

**Deferred minors:**
- the two hops parse `Authorization` slightly differently (no bypass: the orchestrator forwards the token it verified);
- a token can expire during a long agent run;
- `make ask Q=...` is shell-interpolated by make;
- the Dockerfile has no deps-only layer, and base images are not pinned by digest.

## For the docs site
- A sequence diagram of the token's journey (persona → Keycloak → orchestrator → gateway → tool).
- The "excessive agency" demo: the same question from both personas, with different outcomes.

## Next
M3: the security layer. It covers guardrails, Brazilian PII detection, pseudonymization with the Valkey vault, and the security trace. It must also cover ADR 0004's known gaps (validation errors echoing values, the user's prompt reaching the LLM unfiltered, EI company names).
