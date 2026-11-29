# M2 · 01 — Keycloak, client credentials and JWT verification

- **Date:** 2026-11-29
- **Commits:** `a5d9b15..8496692`
- **Lab challenge:** B (OAuth2 Cognito M2M)

## Context
In the lab, challenge B meant creating a Cognito M2M client with the scopes `supplychain/read` and `supplychain/write`, and pointing the runtime's inbound JWT auth at it with `allowedClients`, because M2M tokens carry no `aud`. Here, Keycloak plays Cognito, and the verification is our own code.

## What was built
- **`packages/security`**, the shared security core, born in M2:
  - `auth/model.py`:
    - `Principal(client_id, scopes)`;
    - `Credentials(token)`, whose repr is always `Credentials(***)`;
    - the constants `READ`/`WRITE`.
  - `auth/policy.py`: `authorize(principal, scope)`.
  - `auth/ports.py`: the `TokenVerifier` Protocol.
  - `auth/jwks.py`: `JwksTokenVerifier`, which checks the RS256 signature (PyJWT `PyJWKClient`, cached keys, a timeout), `iss`, `exp`/`nbf` with 30 s leeway, and the client (`azp` for Keycloak or `client_id` for Cognito) against an allow-list.
- **`infra/keycloak/realm-supplychain.json`:**
  - the realm, the two client scopes, and the clients `analyst-client` (read) and `supervisor-client` (read + write);
  - only service accounts, with every user flow disabled;
  - `fullScopeAllowed: false`;
  - secrets as `${ANALYST_CLIENT_SECRET}` placeholders.
- **`compose.yaml`:**
  - Keycloak 26.8.2 in `start-dev --import-realm`;
  - `KC_HOSTNAME=http://localhost:8180`, so the issuer is stable for every network;
  - ports bound to 127.0.0.1;
  - a health check on the management port.
- **Scripts:**
  - `scripts/init-env.sh` fills `.env` with random secrets and never overwrites one;
  - `scripts/token.sh analyst|supervisor` gets a token.

## How it works
1. A persona sends a POST with `grant_type=client_credentials` and its client id and secret to Keycloak.
2. It gets a 5-minute JWT. The real claims, checked live:
   - analyst: `azp=analyst-client`, `scope="supplychain/read"`;
   - supervisor: `scope="supplychain/read supplychain/write"`;
   - both: `iss=http://localhost:8180/realms/supplychain` and **no `aud`**, exactly like the lab's Cognito M2M tokens.
3. A verifier fetches the realm's JWKS (cached) and checks the token.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| Allowed clients instead of `aud` | Require `aud` | Client-credentials tokens have no meaningful audience (the same lesson as the lab's `allowedClients`). |
| Only `RS256` is accepted | Any algorithm in the header | It blocks `alg: none` and HS256/RS256 confusion attacks (both are tested). |
| The issuer and the JWKS URL configured separately | One URL | In containers, keys are fetched over the internal network (`keycloak:8080`), while the issuer stays `localhost:8180`. |
| Secrets as realm placeholders plus a generated `.env` | Commit dev secrets | Nothing secret in git. Keycloak substitutes the placeholders natively, so no render step was needed. |
| `InvalidTokenError` has a fixed message | Pass a reason | No caller can accidentally put token data in an error. |

## Problems and fixes
- None blocking. Keycloak substituted the secret placeholders natively, so the fallback render script the plan reserved was not needed.

## Verification
- Unit and adapter tests, with **no Keycloak**: an RSA key is generated in the test, and the JWKS is served by a tiny local HTTP server.
  - The happy path, and the Cognito-style `client_id` claim.
  - `test_rejects_bad_tokens`: expired, nbf in the future, wrong issuer, another key, a client not allowed, `alg: none`, HS256, malformed, empty.
  - The JWKS unreachable: it **fails closed** within the timeout.
  - Error messages never contain the token.
- **Integration** with the real Keycloak (`tests/integration/test_keycloak_tokens.py`): the analyst token is read-only, the supervisor's can write, and a tampered signature is rejected.

## For the docs site
- Put the decoded analyst and supervisor tokens side by side, and explain "why no `aud`".
- Show the attack table: each forged-token variant and the check that stops it.

## Next
The gateway and the orchestrator use the verifier (entry 02).
