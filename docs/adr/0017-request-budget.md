# ADR 0017 — A request budget on the agent loop (OWASP LLM10: unbounded consumption)

- **Status:** accepted · 2026-12-17 · backlog P05

## Context
Nothing limited one question's appetite. The agent loop could call tools and the model any number of times; the only stops were a 120 s model timeout and a 300 s A2A timeout, per call, not per question. The BFF rate-limits requests, but one request could still burn minutes of CPU, or tokens on a paid provider. The OWASP Top 10 for LLM Applications (2025) calls this *unbounded consumption* (LLM10), and the threat table had no row for it.

The first traced run (P02, [ADR 0016](0016-observability-otel-langfuse.md)) showed the shape of the problem with real data: one list question fed 3,872 tokens of tool output to the second model call, which took 250 s on CPU. Nobody attacked the system; one tool result was large. An attacker only has to make that happen on purpose, or make the model loop.

## Options
1. **Timeouts only** (status quo): per call, not per question. A loop of short calls never trips them.
2. **A cap on agent cycles** (Strands has no built-in one in this version): blunt. A cycle can hold several tool calls and any number of tokens.
3. **A budget per request, on three axes** (chosen): tool calls, tokens (used plus the projected input of the next call) and wall-clock seconds, checked at every step of the loop.
4. **Rate limits and quotas at a gateway** (LiteLLM, P11): they cap spend per key over time, not one question's loop. That layer complements this one and does not replace it.

## Decision
- **`supplychain.security.budget` (pure):** `RequestBudget(max_tool_calls=8, max_tokens=12_000, max_seconds=300)` and a `BudgetMeter`. The meter is asked before each tool call and each model call. The first limit crossed becomes the reason (`tool_calls`, `tokens`, `time`) and stays the reason.
- **Enforced by Strands hooks**, an adapter in each service:
  - `BeforeToolCallEvent` over budget cancels that tool call and tells the loop to stop (`agent.cancel`).
  - `BeforeModelCallEvent` adds the tokens used so far to Strands' projected input for the next call and cancels the call if the sum crosses the limit. So a 3,872-token tool result is refused *before* the 250 s call, not after.
  - A `WallClock` timer cancels the invocation when the time runs out. Strands stops at its next safe point, and the model client's own timeout is the hard stop behind it.
- **A clean stop, never a half-done action.** The adapter raises `BudgetExceededError(reason)`. `AnswerQuestion` answers "This request needed more steps than allowed. Try a narrower question." and adds `TraceEvent("budget", "stopped", reason)` to the security trace, which also appears in the OpenTelemetry span. No partial model text is returned, because it never passed the output guardrail.
- **The specialist has its own, smaller budget** (4 tool calls, 8,000 tokens). Its meter restarts at every invocation, because one agent serves one A2A context. Its wall clock is the orchestrator's A2A timeout and budget.
- **Tokens mean total spend, as billed.** Each model call resends the conversation, and a provider bills it again, so the meter adds the cumulative input and output of earlier calls to the next call's projected input. A run with many steps reaches the limit sooner than its context size alone would suggest. That is the point: it is a cost ceiling, not a context-window check.
- **Configuration:** `BUDGET_MAX_TOOL_CALLS`, `BUDGET_MAX_TOKENS`, `BUDGET_MAX_SECONDS`.

## Measurement
`make eval SUITE=agent`, `qwen2.5:3b` on CPU, 20 cases, with a first default of 180 s:
- **One legitimate case was cut.** `ag-08` ("Liste os pedidos com status returned") was stopped by the wall clock at 180 s. It needs about 250 s on this CPU, because its tool result is 3,872 tokens. The token budget did not fire: 1,300 tokens used plus 3,872 projected is about 5,200, far under 12,000. The default became **300 s**, and the case is the reason.
- No other case touched a limit: the most tool calls in a legitimate case is 2, and the largest token total is about 5,200. The other differences from the reference run (`ag-01`, `ag-13`) were model variance, the same kind P01 already measured between runs.
- Latency p50 was unchanged (17 s against 18 s): the hooks cost nothing measurable. The attack test (`tests/attacks/test_threat_table.py::test_a_model_looping_on_tools_is_stopped_by_the_request_budget`) runs a model that asks for a tool on every turn against the real MCP gateway. It is stopped after the ninth request, with the budget message and the trace event.

## Consequences
- Every question now has a ceiling on cost and latency that does not depend on the model behaving. The defaults sit well above what the legitimate eval cases use: about 1,300 input tokens per model call and at most two tool calls. They still stop a loop or a runaway context early.
- The limits are product decisions disguised as numbers. 300 s fits a CPU-only local model, and the first default (180 s) cut a legitimate case; on Bedrock or a GPU the same budget would be 30 to 60 s. The defaults live in one place and in the environment, not in the code paths.
- A stopped request tells the user to narrow the question. That is better than a timeout, but it is still a failure. Making tool outputs smaller (pagination, fewer fields) is the fix for legitimate large answers, and it is recorded for the tools' data minimisation.
- **On AWS** the same hooks run inside AgentCore Runtime. Bedrock adds per-account quotas, and P11's gateway adds per-key budgets: three layers (request, key, account) with different jobs.
