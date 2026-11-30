# M7 · 01 — A panel that shows the security working

- **Date:** 2026-11-29
- **Commits:** BFF..HEAD

## Context
Everything so far was visible only through tests and the trace JSON. The panel lets someone watch each layer act, and it is where the one human-only action lives: revealing a real value.

## What was built
- `services/bff`:
  - the application layer: personas, server-side sessions, and the `Chat` and `Reveal` use cases, with an audit log;
  - adapters: Keycloak client credentials with a token cache, the orchestrator's AgentCore HTTP contract, and the FastAPI API.
- `web/`: a React 19 + Vite + TypeScript panel with a persona switch, chat, example prompts, security-trace chips and reveal buttons.
- One container (a multi-stage build: the Node build, then the Python BFF serving the static files), on the private network, port 127.0.0.1:8000. A new Valkey user, `bff`, can only read `rev` keys.

## How it works
```
browser (cookie sid=<random>) ─▶ bff ─(client credentials)─▶ keycloak
                                  └─(Bearer + AgentCore session header = sid)─▶ orchestrator
supervisor clicks <PERSON_1> ─▶ bff: token has supplychain/write? actor owns it? ─▶ vault GET rev ─▶ value on screen
                                    audit: "reveal by supervisor-client of a PERSON pseudonym"
```

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| BFF with server-side sessions | SPA with PKCE in the browser | M2M personas have secrets; tokens never reach JavaScript |
| Same origin (BFF serves the build) | Separate web container + CORS | Fewer moving parts and no CORS policy to get wrong |
| JSON, not SSE | Streaming | The AgentCore contract here doesn't stream |
| Valkey user `bff` with read on `rev` only | Reuse the gateway user | Least privilege: reveal can't write or tokenize |

## Verification
- `services/bff/tests` (23 tests):
  - sessions are unguessable and bound to a persona; a forged cookie gets 401;
  - the persona can't be switched from the body;
  - the analyst gets 403 on reveal, and another actor's token is not found;
  - reveal is audited without the value, and needs a token shape;
  - an orchestrator or vault that is down gets 503 with no details;
  - token caching works, and the orchestrator call carries the session header.
- `web` (vitest): splitting text into pseudonym tokens; markup stays text.
- Live: the containerized stack answers through the panel (see the GIF in the README).

## For the docs site
Use the GIF, plus a sequence diagram of the reveal.

## Next
M8: the Astro documentation site built from this journal.
