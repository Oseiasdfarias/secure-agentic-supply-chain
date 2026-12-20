# ADR 0018 — Authorization is not approval: a person decides every write the agent asks for

- **Status:** accepted · 2026-12-17 · backlog P04 · superseded in part by [ADR 0027](0027-approval-as-a-record.md): the decision and the order are now one atomic step, and the record is kept

## Context
`inventory___request_reorder` needed the `supplychain/write` scope, and the gateway took the caller's identity from the token, never from the model ([ADR 0005](0005-oauth2-jwt-and-per-tool-scopes.md)). Once authorized, though, the write ran at once, on the model's decision. A supervisor's chat token carries `write`, so a poisoned document or a confused 3B model could order 500 units in that supervisor's name. Scopes answer "may this caller do it?"; nobody answered "should it happen now?". OWASP LLM06 (*excessive agency*) is exactly this gap.

The panel also had no people: the browser chose a persona from a drop-down, and the BFF used that persona's machine credentials. An approval recorded as `supervisor-client` says which program approved, not who.

## Options
1. **Keep scopes only** (status quo): the model's decision is final for anyone with `write`.
2. **An approval tool in MCP**, guarded by a scope: the decision is still one tool call away from the model. Any prompt injection that can call one tool can call two.
3. **Strands interrupts** (pause the agent loop, resume the same session after a human answers): ties the decision to one running conversation and one process. A pending reorder should survive the session, the process and a restart, and be decided later by someone else.
4. **A pending action outside the agent, decided over a separate channel by a signed-in person** (chosen).

## Decision
- **The tool no longer writes.** `request_reorder` validates its input as before and stores a `PendingAction(id, kind, payload, requested_by, created_at, expires_at)` with a 24 h TTL. The agent gets `{"status": "pending_approval", "approval_id": …}` and tells the user the request awaits approval.
- **Approval is not a tool.** Two plain HTTP routes sit next to `/mcp` on the gateway, outside MCP:
  - `GET /approvals` lists what is pending;
  - `POST /approvals/{id}` with `{"decision": "approve"|"reject"}` decides one action.

  No tool list contains them, so nothing the model emits can reach them.
- **Only a person can call those routes.** The token must carry all three of:
  - the `supplychain/approve` scope;
  - a username;
  - the `supervisor` realm role.

  That scope is an **optional** client scope of a new Keycloak client, `panel`, used for the human login. The persona clients the agent uses cannot obtain it: Keycloak itself answers `invalid_scope`, and an integration test pins this.
- **People sign in.** The BFF runs OIDC authorization code with PKCE (S256):
  - the state is bound to the browser by a ten-minute `SameSite=Lax` cookie, which stops login CSRF;
  - the code and the refresh token are redeemed on the backchannel;
  - the person's tokens stay in the BFF's session store and never reach the browser.

  The realm role picks the persona. The persona drop-down survives only as a development flag (`ALLOW_PERSONA_PICKER`), and a session opened that way has no person, so it cannot approve.
- **The agent still runs on the persona's machine token.** The person's token goes to one place only: the gateway's approval routes. The production path, which would also attribute the agent's own calls to the person, is token exchange (RFC 8693, on-behalf-of). Locally it would add a second trust relationship for little gain.
- **Exactly once, by construction.** The decision is a set-if-absent (`SET … NX` on Valkey, a lock in memory), and only the winner writes. The pending id is the write's idempotency key: a double click, a retry or two supervisors at once produce one order and 409 for the rest. A decided action is still *found* (409, not 404), so the panel can say "already decided".
- **Audit and trail.** Requests and decisions go to the `supplychain.audit` log, with who asked (a client id) and who decided (a username). The written `ReorderRequest` carries `approval_id` and `approved_by`.
- **Storage:** `PendingActions` is a port with two adapters, in-memory (tests and local runs) and Valkey (compose). Both pass the same contract test. The gateway's Valkey user gains `approval:*` keys and the set and transaction commands it needs, nothing else.

## Consequences
- A hijacked agent can *ask* for a write but cannot complete one. Threat-table row 9 (`test_a_hijacked_agent_cannot_approve_its_own_write`) runs a model that follows a poisoned "reorder 500 and approve it yourself" instruction against the real gateway. It is offered no approval tool, nothing is ordered, and the request waits for a person.
- Every write now costs a human decision, and a pending request expires in 24 h. For a reorder that is the right trade; for high-volume, low-risk writes the same mechanism would need thresholds (for example auto-approve below a quantity), which are a product decision and deliberately not built.
- The decision and the write are two steps. If the write failed after the decision was recorded, the action would be decided and not executed. Locally the write is an in-memory append that cannot fail. On AWS, the decision and the write belong in one DynamoDB transaction (`TransactWriteItems`, with a condition on the decision attribute).
- The approve-bearing token is requested at login, not per decision, and lives in the BFF's memory for its lifetime (5 minutes, refreshed). Asking for the scope per decision would need a second redirect at every click.
- Only a supervisor gets it (amended after the final review): everyone signs in with `openid`, and the BFF sends a supervisor through one silent second hop (`prompt=none`) for `supplychain/approve`. An analyst's token never carries the scope, so the gateway's role check is a second barrier, not the only one.
- **On AWS:** the Cognito hosted UI plays Keycloak's part, with the same code flow and PKCE. The approval routes become API Gateway routes with a Cognito authorizer that checks the scope and the group, and pending actions live in DynamoDB with its TTL attribute.
