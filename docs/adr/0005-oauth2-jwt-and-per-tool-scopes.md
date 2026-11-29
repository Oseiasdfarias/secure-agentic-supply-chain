# ADR 0005 — OAuth2 client credentials, JWT verification at every hop, per-tool scopes

- **Status:** accepted · 2026-11-29

## Context
Lab challenge B secured the orchestrator with a Cognito M2M client (client credentials) and custom scopes `supplychain/read` and `supplychain/write`. The design also requires that an LLM cannot do more than its caller is allowed to (OWASP LLM "excessive agency").

## Decision
- **Keycloak plays the role of Cognito locally.** It has a realm `supplychain`, the two client scopes, and two confidential clients with service accounts:
  - `analyst-client` gets read;
  - `supervisor-client` gets read and write.

  Secrets are placeholders in the realm export, filled from a git-ignored `.env`.
- **The token is verified at every hop** (defence in depth):
  1. **Orchestrator:** a `BearerAuthMiddleware` verifies the JWT and requires `supplychain/read`, answering 401 or 403 before the handler runs. `AnswerQuestion` authorizes again.
  2. **Gateway:** the MCP SDK's bearer auth uses the same `TokenVerifier` and requires `supplychain/read` server-wide. Each tool has a `@requires_scope(...)` decorator.
- **The checks** (all offline-first: a token whose header is not `alg: RS256` with a `kid` is rejected before any network call):
  - an RS256 signature via the JWKS;
  - the issuer;
  - exp/nbf with leeway;
  - the client (`azp` or `client_id`) in an allow-list;
  - **access tokens only**: `typ: Bearer` (Keycloak) or `token_use: access` (Cognito). An ID token is refused.

  **`aud` is not used**, because client-credentials tokens don't carry a meaningful audience, the same as Cognito M2M in the lab. The MCP SDK's `validate_token_resource` is therefore explicitly `False`.
- **The orchestrator forwards the caller's own token** to the gateway, so the agent acts *on behalf of* the caller and can never exceed the caller's scopes.
- **Identity for writes comes from the token:** `inventory___request_reorder` records `requested_by` from the verified client id. A `requested_by` argument from the model is ignored.
- **DNS-rebinding protection is configured separately from the bind address** (`ALLOWED_HOSTS`), so the gateway can bind `0.0.0.0` in a container and still reject foreign `Host` headers.
- **Tokens are never logged, printed or echoed:** `Credentials.__repr__` is `Credentials(***)`, and `InvalidTokenError` has a fixed message. Scripts pass secrets and tokens to `curl` on stdin, never as arguments visible in `ps`.
- **Verification never blocks the event loop:** async callers run the sync verifier in a worker thread, so a slow JWKS endpoint cannot freeze every request.

## Known risks (accepted for now)
- **Token passthrough without audience.** The gateway accepts the caller's token, which the orchestrator also accepted, and `aud` is not checked. Any service trusting this realm and these allowed clients would accept the same token. The MCP specification warns against this pattern. It is acceptable for two internal services and machine clients. **Planned:** token exchange (an agent-specific token with an audience) when user login arrives (BFF, M7).
- **Key revocation window.** The JWKS document is cached for 5 minutes (`JwksOptions.jwks_cache_seconds`), so a key removed from the realm stays trusted for at most that long. There is no per-key cache, which would never expire.
- **Keycloak runs in `start-dev`** (in-memory database, no TLS, bootstrap admin). It is for local development only, and is bound to 127.0.0.1. The AWS phase uses Cognito.

## Alternatives
- **Token exchange** to give the agent its own token: more realistic for user→agent delegation, but unnecessary for machine clients. It can come with user login (BFF, M7).
- **Checking scopes only in the orchestrator:** a compromised or prompt-injected agent could then call write tools. The gateway must enforce them too.

## Consequences
- Local runs need Keycloak (`make up`). There is no "auth disabled" mode, so the system is secure by default.
- The AWS phase swaps the issuer and JWKS URL for Cognito. The verifier and the decorator stay the same.
