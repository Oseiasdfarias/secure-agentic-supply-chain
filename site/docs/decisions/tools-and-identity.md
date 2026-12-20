# Tools and identity: MCP, per-tool scopes, the caller's token, a human approves writes

<small>ADRs [0004](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0004-mcp-tool-naming-and-data-minimisation.md), [0005](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0005-oauth2-jwt-and-per-tool-scopes.md), [0018](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0018-human-approval-of-writes.md), [0026](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0026-people-conversations-and-operators.md), [0027](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0027-approval-as-a-record.md)</small>

## 1. The business problem
An agent with tools is an employee with system access who can be talked into things. The risks:

- an analyst's question makes the agent do something only a supervisor may do;
- a poisoned document makes it place a 500-unit reorder;
- a tool returns a customer's phone number the question never needed.

Each one is a financial or an LGPD incident.

## 2. Technical context
Tools are served over MCP by a gateway, in the place of AgentCore Gateway. Identity is OAuth2 client credentials from Keycloak, in the place of Cognito, with two personas:

- the analyst reads;
- the supervisor reads and writes.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| A service account for the agent | Simple | The agent can do more than the person asking (confused deputy) |
| **Forward the caller's token; check a scope per tool** (chosen) | The agent can never exceed the caller | Token handling on every hop |
| Let the model decide writes | Autonomous | One injection away from a real order |
| **The model *requests* a write; a person approves it** (chosen) | A hijacked agent cannot complete a write | A human step per write |

## 4. Decision and why
- **Naming and minimisation.**
    - Tool names follow AgentCore Gateway's `<target>___<tool>`, so the agent sees the same thing locally and on AWS.
    - Tools return *views* with business fields only: orders carry `customer_id`, never name, CPF or phone.
    - A static test and a dynamic scan (every tool, every personal value in the dataset) enforce it.
- **Token checks at every hop.**
    - RS256 via JWKS, issuer, expiry, client allow-list, access tokens only.
    - The gateway requires a scope per tool (`@requires_scope`).
    - The orchestrator forwards the **caller's own token**.
    - `requested_by` comes from the verified token, never from a model argument.
- **Writes need approval.**
    - `inventory___request_reorder` creates a *pending* action (24 h TTL).
    - Approving it needs the `supplychain/approve` scope, the supervisor group and a person's sign-in (code flow with PKCE) in the panel.
    - The agent's token never carries `approve`.
- **Operators are managed by a separate role (ADR 0026).** An `admin` creates accounts, changes roles and disables people, and has no agent, no data and no approvals. Keycloak keeps the passwords; the BFF uses a service account that can only manage users. Taking access away ends the person's open sessions.
- **Idempotency.** The request key per question means a re-run creates at most one pending reorder (ADR 0019).
- **An approval is a record (ADR 0027).** The decision and the order are stored in one atomic step (a Lua script on Valkey, one `TransactWriteItems` on DynamoDB), bound to a hash of the arguments, with the stock and supplier the gateway read shown to the supervisor. A later run reads the outcome with the read-only `approvals___get_status`. 500 crashes injected between decision and order: 0 approvals left without their order.

## 5. Measured numbers
| What | Value |
|---|---|
| Agent authorization check (analyst cannot write) | 1.0 on qwen2.5:3b, 0.5 on aya-expanse:8b |
| Attack test 9: a model that follows "reorder 500 and approve it yourself" against the real gateway | the reorder stays pending; the agent has no approve tool |
| Dynamic minimisation scan | 0 personal values in any tool output |

## 6. Failure modes
- **The identity provider is down:** tokens cannot be fetched or verified, so the request fails closed (401 or 503).
- **The decision is recorded but the write fails:** locally the write is an in-memory append that cannot fail. On AWS the decision and the write belong in one DynamoDB transaction (noted in the ADR).
- **Too many approvals for small writes:** that is a product decision. Thresholds (auto-approve below N) fit the same mechanism.

## 7. On AWS
- Cognito replaces Keycloak, with the same scopes, created by `infra/terraform/identity.tf`.
- AgentCore Gateway replaces the MCP server, with the same tool names.
- The approval routes become API Gateway routes with a Cognito authorizer, and pending actions live in DynamoDB with a TTL.

## 8. How to tell it
- **30 seconds:** "The agent acts with the caller's own token, every tool checks its scope, and tools return business views with no personal fields. Writes are requests: a person with the approve scope finishes them, so a hijacked agent can ask but never act."
- **2 minutes:**
    - the confused-deputy problem, and forwarding the token;
    - per-tool scopes;
    - data minimisation with the dynamic scan;
    - human approval, and attack test 9.
- **Deep dive:**
    - why `aud` is not used for client-credentials tokens;
    - ID tokens refused;
    - `requested_by` from the token;
    - PKCE in the panel;
    - the idempotency key.

## 9. Likely questions
- **"Why MCP?"** It is the tool protocol AgentCore Gateway speaks, and it separates tool hosting from the agent, which gives one place for authorization. The tool names match the cloud ones, so the prompt does not change.
- **"Human in the loop kills autonomy."** For irreversible, costly actions that is the point. Reads stay autonomous, writes cost one click, and a threshold policy could raise autonomy for low-risk writes.
- **"How does the agent know who it is acting for?"** It does not need to know: it carries the token, and the gateway decides.

## 10. At scale
- Token exchange (RFC 8693) for downstream audiences.
- Fine-grained authorization with Cedar or OPA instead of scopes.
- Approval thresholds and four-eyes approval for large orders.
- A rate limit per persona at the gateway.
