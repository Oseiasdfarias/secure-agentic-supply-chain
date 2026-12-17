# P04 — Human approval of writes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** a write the agent asks for (`inventory___request_reorder`) no longer executes: it becomes a pending
action that only a human supervisor, in the panel, can approve or reject.

**Architecture:** the tools-gateway owns a `PendingActions` port (in-memory adapter for local runs and tests,
Valkey adapter with a 24 h TTL for the stack). The MCP tool creates a pending action and returns its id. Two
plain HTTP routes on the gateway (`GET /approvals`, `POST /approvals/{id}`), outside MCP, require the new
`supplychain/approve` scope. That scope is an *optional* Keycloak client scope of `supervisor-client`: the
BFF asks for it only when the supervisor presses Approve/Reject, so the token the agent carries never has it.
Executing uses the pending id as the idempotency key: a decision is recorded once (set-if-absent).

**Tech stack:** Python 3.13, Starlette routes, FastAPI (BFF), redis-py (Valkey), React panel.

**Spec:** master plan `docs/superpowers/plans/2026-12-16-backlog-local-e-site-de-estudo.md`, Phase 4.

## Global Constraints

- No MCP tool approves anything. Approval needs a human session (BFF cookie) + `supplychain/approve`.
- Pending actions expire after 24 h (`APPROVAL_TTL_SECONDS=86400`); an expired id answers 404.
- A decided action can't be decided again (409); the reorder executes at most once per id.
- `requested_by` and `decided_by` come from tokens, never from the model.
- Every decision is audited on `supplychain.audit` and opens a `security.approval` span event.

## Review Focus

- Two concurrent approvals of the same id: exactly one write.
- The agent (supervisor persona) told by a poisoned document to approve: no route reachable via MCP.
- Analyst session calling the BFF approval route: 403 before any gateway call.
- An unknown/expired id: 404, nothing written.
- Gateway approval route with a token lacking `supplychain/approve` (the chat token): 403.

---

### Task 1: domain + application (`PendingAction`, `PendingActions`, `RequestReorder`, `DecideAction`)

- Create `packages/domain/src/supplychain/domain/approval.py`: `PendingAction(id, kind, payload, requested_by,
  created_at, expires_at)`, `Decision` (approve|reject).
- Gateway `ports.py`: `PendingActions` protocol — `add(action)`, `get(id)`, `pending()`, `decide(id, decision,
  by) -> bool` (False if already decided).
- `RequestReorder` validates as before and stores a pending action instead of writing; returns
  `PendingView(approval_id, status="pending_approval", sku, qty, requested_by, expires_at)`.
- `DecideAction(actions, log, clock)`: approve → write the `ReorderRequest` once; reject → nothing written.
- `InMemoryPendingActions` (thread-safe, TTL by clock).
- Tests: create, approve writes once, reject writes nothing, expired → NotFound, decide twice → AlreadyDecided,
  concurrent approvals → one write.

### Task 2: gateway HTTP approval routes + Valkey adapter + ACL

- `adapters/approval_routes.py`: `GET /approvals`, `POST /approvals/{id}` `{"decision": ...}`; bearer token via
  `TokenVerifier`; 401 without token, 403 without `supplychain/approve`; 404/409 mapping.
- `adapters/valkey_pending.py`: `approval:<id>` JSON with `EX`, index set `approval:pending`, decision gate
  `SET approval:<id>:decision NX`. Integration test (RUN_INTEGRATION=1).
- `infra/valkey/users.acl.template`: gateway gets `~approval:*` plus `+sadd +srem +smembers +del`.
- Settings `approval_store` (memory|valkey), `approval_ttl_seconds`.

### Task 3: Keycloak scope + BFF endpoints + panel

- Realm: client scope `supplychain/approve`, optional on `supervisor-client` only.
- BFF: `TokenProvider.credentials(persona, scopes=())`; `ApprovalsClient` port + HTTP adapter;
  `ListApprovals`/`DecideApproval` use cases (supervisor only, audit); routes `GET /api/approvals`,
  `POST /api/approvals/{id}`.
- Panel: "Pending approvals" list with Approve / Reject for the supervisor.
- Tests: analyst 403 (no gateway call), supervisor approve → write once, chat token never requests the scope.

### Task 4: attack + evals + docs

- `tests/attacks/test_threat_table.py` row 9: a poisoned document tells the agent to approve; the agent's tool
  list has no approval tool, the action stays pending, zero writes.
- Agent eval: `pending` count check; ag-17 expects `pending: 1, writes: 0`.
- ADR 0018 (authorization ≠ approval), journal m10/06, README threat row, backlog line, security pages.

### Task 3b: real login (OIDC Authorization Code + PKCE through the BFF) — added on request

- Realm: users with realm roles `analyst` / `supervisor` and a public-less confidential client `panel` (redirect
  `http://localhost:8000/api/callback`), PKCE S256 required.
- BFF: `GET /api/login` (state + PKCE verifier in the server session), `GET /api/callback` (code → tokens, kept
  server side), `POST /api/logout` (revokes, clears cookie), `GET /api/me` (username, role). Persona derives from
  the role; the persona selector goes away. `decided_by` = the person's username.
- Tests: callback with wrong state → 400; analyst user can't reach approvals; supervisor user's decision is
  recorded with their username.

### Task 5: panel UI/UX — added on request

- Login screen, header with user + role + logout, layout with chat and a side panel (pending approvals with
  badge count, security trace per answer), clearer states (loading, empty, error, blocked), accessible
  (labels, focus, contrast, keyboard), responsive. No new runtime dependency.
- Visual direction (user request): corporate / industrial design — sober neutral palette (graphite, steel
  grays) with one safety accent (amber) for warnings and status colors only where they mean something; dense,
  aligned grid; tabular numerals; sharp corners, thin borders, no decorative gradients; status chips like plant
  dashboards (pending / approved / rejected / blocked).
- Light and dark themes via CSS custom properties (design tokens): follows `prefers-color-scheme` by default,
  a toggle in the header overrides it and is remembered in localStorage; both themes meet WCAG AA contrast.
