# M3 · 03 — Pseudonymization at both hops

- **Date:** 2026-11-29
- **Commits:** `62f7cd4..7b6945d`
- **Lab challenge:** A (+ closing ADR 0004 gaps 1 and 2)

## Context
Two places see personal data: the **prompt** (the user types it) and **tool results** (the business data). Both must be pseudonymized before the LLM, and tool arguments must be resolved back before the business logic runs.

## What was built
- **Gateway:**
  - `PiiBoundaryMiddleware`, one MCP `ServerMiddleware` around every `tools/call`;
  - two tools that need people, `orders___get_delivery_details` and `customers___find_orders_by_cpf`;
  - `Customer`/`Driver` domain entities (their repr hides data), with repositories.
- **Orchestrator:** `AnswerQuestion` pseudonymizes the prompt with the caller's tokens. The response reports `pii` counts by type, and the system prompt explains the tokens.

## How it works
```
analyst: "Quais pedidos tem o cliente de CPF 457.294.125-41?"
orchestrator → "… CPF <CPF_1>?"                      (Valkey user 'orchestrator': write-only on values)
LLM → customers___find_orders_by_cpf(cpf="<CPF_1>")
gateway middleware → resolves <CPF_1> → real CPF      (Valkey user 'gateway')
use case → orders + customer name
gateway middleware → "customer_name": "<PERSON_2>"    (pseudonymized on the way out)
LLM → answer with order ids, no raw CPF or name
```

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| One middleware at the gateway | Pseudonymize inside each tool | One place to review. New tools are covered automatically. |
| Tools are text-only (`structured_output=False`) | Keep structured output | `structuredContent` would be a raw copy that bypasses the boundary, and the client requires it when an output schema exists. |
| Pre-tool validation errors replaced with a fixed text | Pass the SDK message through | It echoed the received value (ADR 0004 gap 1). |
| Fail closed on vault/detector errors | Best effort | Raw data must never pass. |
| A shared vault, with the caller's client id as actor | One vault per service | The orchestrator's `<CPF_1>` must mean the same CPF at the gateway. |

## Problems and fixes
- **`structuredContent` vs the output schema:** the client rejected results once the middleware dropped `structuredContent`. Making the tools text-only is the right fix anyway.
- **spaCy's JSON `{` as PERSON** (see entry 01).
- **A flaky end-to-end assertion:** `qwen2.5:3b` once answered the stock question without the digit. It passed on reruns, and the assertion now also accepts "eight". This is a real limit of a 3B model on CPU.

## Verification
- **Gateway over real HTTP** (Presidio + in-memory vault):
  - delivery details carry only tokens;
  - a `<CPF_1>` argument is resolved for the lookup;
  - unknown or foreign tokens are not resolved;
  - **a validation error with a CPF in it comes back as `invalid arguments for …`**;
  - **every tool** returns no raw personal value;
  - vault down → `security layer unavailable`.
- **Orchestrator:**
  - the agent receives `Pedidos de <PERSON_1>, CPF <CPF_1>, tel <PHONE_1>?`;
  - tokens are scoped to the caller;
  - vault down → the agent is never called.
- **Live:** with real Keycloak tokens and the gateway container, the orchestrator's Valkey user tokenized C001's CPF and the gateway resolved it.
- **End to end** (Keycloak + Valkey + gateway + orchestrator + qwen2.5:3b): 12 integration tests. The new one: the analyst asks for orders by a real CPF → `pii={"CPF": 1}`, the answer lists C001's orders, and no raw CPF or name appears.

## For the docs site
- **The sequence above is the main story of the project:** show it as an animated sequence diagram.
- "One middleware guards every tool": the review value of a single boundary.

## Next
M3b covers the guardrails: denied words, prompt injection (including the poisoned KB documents), the output filter (`DISC-…` codes, residual PII), the **security trace** returned with each answer, and the attack-scenario tests.
