# ADR 0011 — A panel that holds no secrets, and reveal as a human action

- **Status:** accepted · 2026-11-29

## Context
The lab's UI was a static site plus a chat Lambda behind API Gateway, which signed in with Cognito. This project needs a demo panel that shows the security layers at work. Two things it must never do: put OAuth secrets or tokens in the browser, and hand real personal data to the model.

## Decision
**Backend for frontend (`services/bff`, FastAPI).**
- **Secrets:** the BFF holds both personas' client secrets. It gets tokens with OAuth2 client credentials from Keycloak and caches each until 30 s before it expires.
- **Sessions:** server-side. The browser gets only an unguessable id (`secrets.token_urlsafe(32)`) in an `HttpOnly`, `SameSite=Strict` cookie scoped to `/api`.
  - A session is bound to one persona when it starts. The request body can't change it.
  - The same id is the AgentCore session id sent to the orchestrator, which closes ADR 0008's open point: people who share a persona get unguessable, server-issued sessions.
  - Sessions expire after 8 hours, and at most 10,000 are kept.
- **Chat:** `POST /invocations` on the orchestrator, with the persona's bearer token and the `X-Amzn-Bedrock-AgentCore-Runtime-Session-Id` header. Answers come back as JSON, not streamed, because the orchestrator's AgentCore contract doesn't stream.
- **Failures:** if the orchestrator is down, the panel gets `503 {"error": "agent unavailable"}`; if the vault is down, `503 vault unavailable`. Neither carries details.

**Reveal is a panel action by a person, never a tool of the model.**
- It needs a persona token carrying `supplychain/write`, so the analyst gets 403.
- It resolves only pseudonyms of the persona's own actor, because tokens are actor-scoped (ADR 0006). A token of another actor is "not found".
- It accepts nothing but a token shape (`<TYPE_n>`).
- The BFF connects to Valkey as a new ACL user, `bff`, that can only `GET` `pii:*:rev:*` keys: it can read encrypted values for reveal and can never write.
- Every reveal is logged to `supplychain.audit` with the actor and the data type, never the value.

**Panel (`web/`, React 19 + Vite + TypeScript, plain CSS).**
- **Same origin:** it is built into the BFF image and served by it, so there is no CORS and no token in JavaScript.
- **Layout:** chat, example prompts (stock, a CPF, a prompt injection, a document question, a write action), and a persona switch that starts a new session.
- **Security trace:** each event of the last answer is a chip, coloured by action (blocked/quarantined/withheld red, flagged/masked amber, pseudonymized/recalled blue).
- **Pseudonyms:** tokens in an answer are buttons, and only the supervisor's are enabled.
- **Safe rendering:** text is always rendered as React text nodes, never as HTML, and a Content-Security-Policy restricts scripts to the page's own origin.
- **External model notice:** with an external provider, a "synthetic data only" banner is shown, as the design requires.

## Consequences
- **Not production:** in-memory sessions don't survive a restart and don't scale out; a session store (Valkey, DynamoDB) would. The cookie isn't `Secure` because it runs locally on HTTP; behind TLS it must be.
- **CSRF:** `SameSite=Strict` plus a JSON body cover it for this demo. A production BFF would add a CSRF token or check `Origin`.
- **On AWS:** the panel becomes S3 + CloudFront, the BFF a Lambda or container behind API Gateway with Cognito client credentials and Secrets Manager, and sessions DynamoDB.
