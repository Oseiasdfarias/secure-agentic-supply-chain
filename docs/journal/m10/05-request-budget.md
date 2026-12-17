# M10 · 05 — A ceiling on every question (backlog P05)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P05"`
- **Lab challenge:** —

## Context
One question could loop on tools or read a huge tool output with nothing to stop it except per-call timeouts. The first traced run (M10 · 04) showed a 3,872-token tool result costing 250 s of CPU in a single model call. P05 asked for a per-request budget and a threat-table row for OWASP LLM10. The decision is in [ADR 0017](../../adr/0017-request-budget.md).

## What was built
- `packages/security/.../budget.py` (pure): `RequestBudget` (8 tool calls, 12,000 tokens, 300 s) and `BudgetMeter`, where the first limit crossed is the reason.
- `services/orchestrator/.../adapters/budget_hooks.py`:
  - `BudgetHooks` acts on `BeforeToolCallEvent` (cancel the tool and stop the loop) and on `BeforeModelCallEvent` (tokens used plus the projected input);
  - `WallClock` is a timer that calls `agent.cancel` when the time budget runs out.
- `StrandsChatAgent(…, options=AgentOptions(budget=…))` raises `BudgetExceededError(reason)`. `AnswerQuestion` turns it into a fixed answer and a `budget/stopped/<reason>` trace event.
- `services/kb-specialist/.../adapters/budget_hooks.py`: `SpecialistBudget` (4 tool calls, 8,000 tokens), reset at every invocation.
- `BUDGET_MAX_TOOL_CALLS`, `BUDGET_MAX_TOKENS` and `BUDGET_MAX_SECONDS`, and a new threat-table row (README and site).

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Three axes (tool calls, tokens, time) | A cap on agent cycles | A cycle can hold several tool calls and any number of tokens; each axis stops a different failure. |
| Tokens checked *before* the call, with Strands' projection | Count after the call | The expensive part is the call itself; refusing it after the fact saves nothing. |
| A fixed answer, no partial text | Return what the model had so far | Partial text never passed the output guardrail. |
| Budget in the security package, hooks per service | One shared hook module | Services stay independent (import contract); the hooks are about 30 lines each. |
| 300 s by default | 180 s | Measured: 180 s cut a legitimate case on CPU. |

## Results (2026-12-17)
- The attack test runs a model that asks for a tool on every turn against the real gateway, and stops it after the ninth request.
- The agent eval with a first default of 180 s cut `ag-08`, a list question whose tool output is 3,872 tokens and which needs about 250 s on CPU. No other case came near a limit: at most 2 tool calls and about 5,200 tokens. The default moved to 300 s. Latency p50 stayed at 17 s, against 18 s before.
- Cancelling Strands mid-stream logs `RuntimeError: generator didn't stop after athrow()` from the Ollama client's stream. The answer and the trace are correct; it is noise from the cancelled generator.

## Verification
- `packages/security/tests/unit/test_budget.py`: defaults, validation, each axis, the reason that sticks.
- `services/orchestrator/tests/adapters/test_budget_hooks.py`: a token-budget cancel before a 3,872-token call; a tool cancel that also stops the loop; a wall-clock cancel and disarm.
- `services/kb-specialist/tests/adapters/test_budget_hooks.py`: the reset per invocation, and the specialist built with the hook.
- `tests/attacks/test_threat_table.py::test_a_model_looping_on_tools_is_stopped_by_the_request_budget`.
- `make eval SUITE=agent` with the budget on.

## Files
- `packages/security/src/supplychain/security/budget.py`; `services/orchestrator/.../adapters/{budget_hooks,strands_agent}.py`, `application/{errors,use_cases}.py`, `main.py`; `services/kb-specialist/.../adapters/{budget_hooks,strands_specialist}.py`.
- `tests/attacks/test_threat_table.py`, `README.md`, `site/docs/security*.md`, `.env.example`.
