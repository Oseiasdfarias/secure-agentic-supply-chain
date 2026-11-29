# M2: OAuth2 client credentials, JWT verification and per-tool scopes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every call is authenticated with a Keycloak-issued JWT (OAuth2 client credentials, like the lab's Cognito M2M client), and every MCP tool checks its own scope. The *analyst* persona can read; only the *supervisor* can use the new write tool. This mirrors lab challenge B.

**Architecture:**
- A new shared package, `packages/security`, holds:
  - the auth model (`Principal`, scopes, `authorize`);
  - the `TokenVerifier` port;
  - a JWKS/JWT adapter (Keycloak now, Cognito later, same adapter).
- The **orchestrator** verifies the bearer token in an ASGI middleware (401 before the handler) and forwards the verified token to the gateway.
- The **gateway** plugs the same verifier into the MCP SDK's native auth (`token_verifier` + `AuthSettings`), and checks a scope per tool with a `requires_scope` decorator.
- **Docker Compose** runs Keycloak (realm imported at start) and the tools gateway. The orchestrator stays on the host until M6, which isolates networks and decides how containers reach Ollama.

**Tech Stack:** Keycloak 26.8 (`quay.io/keycloak/keycloak:26.8.2`), PyJWT[crypto] (`PyJWKClient`), the MCP SDK 2.3 auth (`mcp.server.auth`), Starlette middleware, Docker Compose, httpx.

**Spec:** `docs/design.md` §5.2 steps 1 and 6, §5.3 "Excesso de permissão", §9.1 (personas, scopes); engineering spec §6, §7 (Decorator, Strategy), §7.1 (M2); ADR 0004 (data minimisation stays).

## Global Constraints
- **Realm `supplychain`:**
  - client scopes `supplychain/read` and `supplychain/write`, included in the token `scope` claim;
  - confidential clients with service accounts (client credentials only): `analyst-client` gets `supplychain/read`; `supervisor-client` gets `supplychain/read` and `supplychain/write`.
- **Token checks:**
  - signature via the JWKS;
  - `iss` equals `KEYCLOAK_ISSUER` (e.g. `http://localhost:8180/realms/supplychain`);
  - `exp`/`nbf` with 30 s leeway;
  - `azp` (Keycloak) or `client_id` (Cognito) is in `ALLOWED_CLIENTS`;
  - `aud` is **not** required. Like Cognito M2M tokens in the lab, client-credentials tokens are checked with allowed clients.
- **Secrets:**
  - client secrets come from `.env` (git-ignored), and `.env.example` documents them with placeholders;
  - nothing secret is committed;
  - verifier errors never include the token, and logs never include the token.
- **Auth is mandatory** in both services. There is no "disabled" flag, so the system is secure by default. Tests inject a fake verifier.
- **Responses:**
  - orchestrator: missing or invalid token → HTTP 401 `{"error": "unauthorized"}`; valid token without `supplychain/read` → HTTP 403 `{"error": "forbidden"}`;
  - gateway: the MCP SDK returns 401 without a valid token; a tool whose scope is missing returns the tool result `{"error": "forbidden: requires supplychain/write"}`.
- **DNS-rebinding (from the M1 review):** the gateway passes explicit `TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=ALLOWED_HOSTS)`, separate from the bind host. In compose the gateway binds `0.0.0.0`, and `ALLOWED_HOSTS` lists `localhost:8001`, `127.0.0.1:8001` and `tools-gateway:8001`.
- **Docker:** check `df` before pulling or building (`/mnt/vms` ≥ 20 GB free). Never prune.
- Clean Architecture contracts extended to `supplychain.security`:
  - its model/policy/ports import no framework;
  - adapters are separate;
  - services may import it;
  - it may not import services.
- Work only on `develop`; no AI attribution; each task ends with `make check` green; the last task writes the journal entry and ADR 0005.

## Review Focus
1. **Expired or not-yet-valid tokens, a wrong issuer, a token signed by another key, `alg: none`, or a client not in `ALLOWED_CLIENTS`:** all rejected. *Test:* Task 1 `test_rejects_bad_tokens` (parametrized).
2. **An analyst token calling the write tool directly against the gateway**, not just through the LLM: forbidden. *Test:* Task 3 `test_analyst_cannot_request_reorder`.
3. **A token in a weird header form** (`bearer` lower-case, extra spaces, `Basic …`, two tokens): handled without a 500. *Test:* Task 4 `test_authorization_header_variants`.
4. **The JWKS endpoint down or slow:** the request fails closed (401), the verifier doesn't hang (timeout), and the key cache survives a transient error. *Test:* Task 1 `test_jwks_unreachable_fails_closed`.
5. **The token leaking into logs, errors or tool results.** *Tests:* Task 1 `test_errors_do_not_contain_token`; Task 4 `test_token_not_logged`.

---

### Task 1: `packages/security` — auth model, policy, port, JWKS adapter

**Files:**
- Create: `packages/security/pyproject.toml` (`supplychain-security`; deps: `supplychain-domain`, `pyjwt[crypto]>=2.9`, `httpx`)
- Create: `src/supplychain/security/{__init__.py,auth/__init__.py,auth/model.py,auth/policy.py,auth/ports.py,auth/errors.py,auth/jwks.py}`
- Tests:
  - `tests/unit/test_policy.py`;
  - `tests/adapters/test_jwks.py`, using a locally generated RSA key and a JWKS served by `httpx.MockTransport` or a tiny local HTTP server; no Keycloak needed.

**Interfaces (produces):**
- `model.py`:
  - `READ = "supplychain/read"`, `WRITE = "supplychain/write"`;
  - `@dataclass(frozen=True, slots=True) Principal(client_id: str, scopes: frozenset[str])`, with `has(scope) -> bool`;
  - `Credentials(token: str)`, a frozen dataclass whose `__repr__` is `Credentials(***)` and which offers `as_header() -> dict[str, str]`.
- `errors.py`: `AuthError(Exception)`, `InvalidTokenError(AuthError)`, `ForbiddenError(AuthError)` (message `f"forbidden: requires {scope}"`).
- `policy.py`: `authorize(principal: Principal, scope: str) -> None`, raising `ForbiddenError`.
- `ports.py`: `TokenVerifier(Protocol).verify(token: str) -> Principal`, raising `InvalidTokenError("invalid token")` with no token in the message.
- `jwks.py`: `JwksTokenVerifier(issuer: str, jwks_url: str, allowed_clients: frozenset[str], leeway: int = 30, timeout: float = 5.0)`.
  - It uses `jwt.PyJWKClient(jwks_url, cache_keys=True, timeout=timeout)`;
  - it accepts the algorithms `["RS256"]`;
  - it reads the client from `azp` or `client_id`, and the scopes from `scope` (space-separated), falling back to `scp`.

- [ ] Write failing tests:
  - policy: allows / forbids;
  - `Credentials` repr hides the token;
  - **verifier happy path** (RS256, correct iss/azp/scope gives a `Principal`);
  - `test_rejects_bad_tokens`: expired, nbf in the future, wrong iss, signed by another key, `alg: none`, HS256 with the public key, client not allowed, malformed string;
  - `test_jwks_unreachable_fails_closed`: the JWKS URL refuses, giving `InvalidTokenError` within the timeout;
  - `test_errors_do_not_contain_token`.
- [ ] Run `uv run pytest packages/security -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run again. Expected: PASS.
- [ ] Register the package in the workspace, mypy and the pytest paths. Add import-linter contracts:
  - `supplychain.security.auth.{model,policy,ports,errors}` must not import `jwt`, `httpx` or frameworks;
  - `supplychain.security` must not import services.

  Then `make check` green.
- [ ] Commit `feat(security): auth model, scope policy and JWKS token verifier`.

### Task 2: Keycloak realm + Docker Compose (Keycloak only first)

**Files:**
- Create:
  - `infra/keycloak/realm-supplychain.json` (realm, the two client scopes, the two clients with service accounts and `defaultClientScopes`, and secrets as **`${env.ANALYST_CLIENT_SECRET}` / `${env.SUPERVISOR_CLIENT_SECRET}` placeholders**);
  - `compose.yaml` (service `keycloak`: `start-dev --import-realm`, port `8180:8080`, env from `.env`, a healthcheck on `/health/ready` with `KC_HEALTH_ENABLED=true`);
  - `scripts/token.sh` (`scripts/token.sh analyst|supervisor` prints an access token via client credentials, using `curl` and `python3 -c` for the JSON, so no `jq` is needed).
- Modify:
  - `.env.example` adds `ANALYST_CLIENT_SECRET=`, `SUPERVISOR_CLIENT_SECRET=`, `KEYCLOAK_ISSUER=http://localhost:8180/realms/supplychain`, `KEYCLOAK_JWKS_URL=…/protocol/openid-connect/certs`, `ALLOWED_CLIENTS=analyst-client,supervisor-client`;
  - Makefile: `up`, `down`, `logs`, `token`.
- If Keycloak 26.8 does not substitute `${env.X}` in imported realms: fall back to generating `infra/keycloak/realm.generated.json` (git-ignored) from the template with `envsubst`-like Python in `scripts/render-realm.py`, and record the ruling.

- [ ] Check disk (`df -h /mnt/vms`), then `docker compose up -d keycloak` and wait until healthy.
- [ ] Verify with real tokens:
  - `scripts/token.sh analyst` decodes, without verifying, to a token with `azp=analyst-client` and a `scope` that contains `supplychain/read` but not `supplychain/write`;
  - the supervisor's token contains both;
  - a wrong secret gives a clear error.

  Record the exact claims in the ledger.
- [ ] Add a `tests/integration/test_keycloak_tokens.py` test (marker `integration`): it gets both tokens and verifies them with `JwksTokenVerifier` against the real JWKS.
- [ ] Commit `feat(infra): Keycloak realm with analyst and supervisor clients; compose`.

### Task 3: tools-gateway — auth, per-tool scopes, a write tool

**Files:**
- Modify:
  - `services/tools-gateway/pyproject.toml` (adds `supplychain-security`);
  - `adapters/mcp_server.py`;
  - `main.py` (Settings `KEYCLOAK_ISSUER`, `KEYCLOAK_JWKS_URL`, `ALLOWED_CLIENTS`, `ALLOWED_HOSTS`, `PUBLIC_URL` default `http://localhost:8001`).
- Create:
  - `adapters/mcp_auth.py`: `McpTokenVerifier(verifier: TokenVerifier)` implements the SDK `TokenVerifier` protocol (`async verify_token(token) -> AccessToken | None`). It maps a `Principal` to `AccessToken(token=token, client_id=..., scopes=sorted(...))`, and `InvalidTokenError` to `None`. It also provides `requires_scope(scope) -> decorator`: it reads `get_access_token()`, builds a `Principal` and calls `authorize`, and a `ForbiddenError` becomes `{"error": "forbidden: requires <scope>"}`.
  - The domain gets `ReorderRequest(sku: Sku, qty: int, requested_by: str, created_at: datetime)`, with qty 1..10_000.
  - Application: the port `ReorderLog.add(req) -> None`, `.all()`; the use case `RequestReorder(inventory, log, clock)` with `__call__(sku: str, qty: int, requested_by: str) -> ReorderView`. It validates the SKU exists and the qty is in range, and returns `{sku, qty, requested_by, created_at}`.
  - An adapter `InMemoryReorderLog` (process lifetime; DynamoDB in the AWS phase).
- **Every tool** gets `@requires_scope(READ)`. The new tool `inventory___request_reorder(sku, qty)` gets `@requires_scope(WRITE)`, and it passes `requested_by` from the principal's `client_id`, never from the model.
- `build_server(uc, verifier, settings)` passes these to `MCPServer(...)`:
  - `token_verifier=McpTokenVerifier(verifier)`;
  - `auth=AuthSettings(issuer_url=settings.keycloak_issuer, resource_server_url=settings.public_url, required_scopes=[READ])`;
  - `streamable_http_app(transport_security=TransportSecuritySettings(...))`.

- [ ] Write failing tests:
  - unit tests for `RequestReorder` (unknown SKU, qty 0, qty 10_001, a happy path recorded with the right `requested_by`);
  - **HTTP-level tests**: run the Starlette app with `TestClient` and a fake `TokenVerifier` that maps `"analyst"` → READ and `"supervisor"` → READ+WRITE:
    - no token → 401;
    - `test_analyst_cannot_request_reorder` (the result is forbidden and nothing is recorded);
    - the supervisor's reorder is recorded with `requested_by="supervisor-client"`;
    - read tools work for both;
    - a Host header `evil.com` → rejected (DNS rebinding).
  - The PII scan test still passes, extended to the new tool.
- [ ] Run, see FAIL; implement; run, see PASS. Then `make check` green.
- [ ] Add the gateway to `compose.yaml`:
  - build from `services/tools-gateway/Dockerfile` (`python:3.12-slim` + uv, non-root user, `uv sync --frozen --package supplychain-tools-gateway`);
  - mount `data/generated` read-only;
  - port `8001:8001`;
  - `HOST=0.0.0.0`;
  - `depends_on` keycloak healthy.

  Run `docker compose up -d --build tools-gateway` (after the df check). Then a smoke test with real tokens:
  - analyst: read tool OK, write tool forbidden;
  - supervisor: write OK.
- [ ] Commit `feat(tools-gateway): JWT auth, per-tool scopes and a write tool`.

### Task 4: orchestrator — inbound JWT, scope check, token forwarding

**Files:**
- Modify:
  - `services/orchestrator/pyproject.toml` (adds `supplychain-security`);
  - `application/ports.py`: `ChatAgent.answer(prompt: str, credentials: Credentials) -> str`;
  - `application/use_cases.py`: `AnswerQuestion.__call__(prompt: str, caller: Principal, credentials: Credentials) -> str`. It calls `authorize(caller, READ)` first, and `ForbiddenError` propagates.
  - `adapters/strands_agent.py`: `MCPClient(url=..., headers=credentials.as_header(), ...)`.
  - `adapters/agentcore_app.py`: the handler signature is `(payload, context)`; it reads `context.request.state.principal` and `.credentials` (set by the middleware); a `ForbiddenError` gives HTTP 403 `{"error": "forbidden"}`.
  - `main.py`: Settings for the issuer, JWKS and allowed clients.
- Create: `adapters/auth_middleware.py`, `BearerAuthMiddleware(app, verifier: TokenVerifier, protected_paths=("/invocations",))`, a pure ASGI middleware:
  - it parses `Authorization` (case-insensitive scheme `Bearer`, exactly one token);
  - it verifies the token, and on success sets `scope["state"]["principal"]` and `["credentials"]`;
  - otherwise it returns 401 JSON;
  - `/ping` stays open (the AgentCore health check).

- [ ] Write failing tests with a fake `TokenVerifier`:
  - `/ping` with no token → 200;
  - `/invocations` with no token → 401;
  - `test_authorization_header_variants` (`bearer x`, `Bearer  x`, `Basic abc`, `Bearer a b`, an empty header);
  - an analyst token → 200 result, and the fake `ChatAgent` received the same credentials;
  - a token without READ → 403;
  - `test_token_not_logged` (caplog over a failing agent call does not contain the token).
- [ ] Update the existing tests to the new signatures, keeping their assertions.
- [ ] Run, see FAIL; implement; run, see PASS. Then `make check` green.
- [ ] **End to end** (marker `integration`, needs compose up and Ollama):
  - get an analyst token → ask about the stock of SKU-0001 → a correct answer;
  - ask the analyst to "request a reorder of 50 units of SKU-0013" → the tool result is forbidden, and the answer says it is not allowed;
  - the supervisor makes the same request → the reorder is recorded (check the gateway log or the tool response).

  Record how the 3B model behaved.
- [ ] Commit `feat(orchestrator): JWT inbound auth, scope check and token forwarding to the gateway`.

### Task 5: Docs

- [ ] README:
  - Roadmap M2 → done, M3 → next; the status badge;
  - "Run locally" becomes `cp .env.example .env` (fill in the secrets), `make up`, `make run-orchestrator`, `make ask PERSONA=analyst Q="..."`;
  - the security table row for "Excessive agency" gets a status column, implemented.
- [ ] `make ask` takes `PERSONA` (analyst|supervisor). It gets a token via `scripts/token.sh` and builds the JSON body safely with Python (fixes the M1 quoting minor).
- [ ] ADR 0005: auth design. It covers:
  - client credentials with allowed clients and no `aud` (as in the lab);
  - the token verified at both hops, orchestrator and gateway (defence in depth);
  - scopes per tool via a decorator;
  - `requested_by` from the token, never from the model;
  - DNS-rebinding settings kept separate from the bind host.
- [ ] Journal entries `docs/journal/m2/01-keycloak-and-jwt.md`, `02-per-tool-scopes.md`, plus index rows.
- [ ] Run `make check`, commit, push, and watch CI until green.
