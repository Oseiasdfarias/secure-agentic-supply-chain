# ADR 0022 — Streaming over SSE: progress live, the answer only after the output guardrail

- **Status:** accepted · 2026-12-17 · backlog P07

## Context
With a 3B model on a CPU, one answer takes from 20 seconds to over a minute: several model calls, tool calls through the gateway, maybe the knowledge-base specialist. The panel showed a spinner for all of it. An interview question was "how do you keep the frontend talking to the backend, both ways?".

Streaming model tokens is the usual answer, and here it is the wrong one. The output guardrail ([ADR 0007](0007-guardrails-and-security-trace.md), [ADR 0015](0015-model-guardrails-cascade.md)) has to see the whole text before anything is released: leaked values, a prompt injection the model repeated, a secret. Re-pseudonymization runs on the whole text too. A token streamed to the browser cannot be taken back.

## Options
1. **Stream tokens, guard a window.** The text is checked in chunks as it streams. Bedrock Guardrails does this in its asynchronous streaming mode. It accepts that a chunk may be shown before a later chunk is blocked. A redaction that spans two windows can be missed.
2. **Stream progress, release the text once** (chosen). What crosses during the run is what the system already shows after it: trace events (types and counts, never values), the name of each tool called, and the stage. The text leaves in one `final` event, after the output guardrail, re-pseudonymization and the degraded notice (ADR 0020).
3. **No streaming, poll a job** (the P12 queue): works for long work, but a poll every second shows the same nothing, later.

**SSE, not WebSocket.** The flow is server to client. The client's messages are ordinary POSTs, which keep cookies, the same-origin check, the one-question-at-a-time limit and the CSRF posture of every other route. SSE is plain HTTP. It passes proxies and the AgentCore Runtime (its SDK sends a generator as `text/event-stream`). It needs no new connection state on the server. WebSocket would add a second protocol and its own authentication for no message we need to push from the browser.

## Decision
- **Events:** `status` (`checking_input`, `thinking`, `checking_answer`), `tool_call` (the name only: arguments are model output the guardrail has not seen), `trace` (a security-trace event, as in the final trace) and `final` (`result` and `trace`, or `error`; `stopped` with the reason when the budget ended the run, ADR 0017).
- **Orchestrator:** a progress sink in a context variable ([progress.py](../../services/orchestrator/src/supplychain/orchestrator/application/progress.py)). The use case emits each trace event as it appends it, and a status per stage. A Strands hook emits `tool_call` ([progress_hooks.py](../../services/orchestrator/src/supplychain/orchestrator/adapters/progress_hooks.py)). The entrypoint returns a generator when the payload says `"stream": true`. The use case runs in a thread with a copy of the context (the span, the caller), and the generator relays its events. The run always ends in exactly one `final`, also on errors, with the same safe messages as the JSON route.
- **BFF:** `POST /api/chat/stream` relays the stream as typed SSE (`event:` and `data:`). A whitelist of types and fields ([use_cases.py](../../services/bff/src/supplychain/bff/application/use_cases.py)) drops anything else. A new kind or field upstream, like a model token, cannot reach the browser by accident. If the orchestrator breaks mid-way, the panel still gets a `final` with an error. The per-session slot is held until the stream ends or the browser leaves.
- **Panel:** `fetch` with a stream reader, not `EventSource`: `EventSource` only does GET, and the question must not travel in a URL (logs, history). While waiting, the bubble shows the stage and the tools called, and the side panel shows the trace being built.
- The JSON route `/api/chat` stays: the worker (ADR 0019), the evals and scripts use it.

## Consequences
- The person sees the work happen. The screen shows "Checking the question…", then `get_stock`, `search_documents`, then "Checking the answer…". The security guarantee is the same as before streaming. A test sends a blocked answer and checks that its text appears in no event; another checks that the BFF drops an invented `model_token` event.
- Time to the first word of the answer does not improve. The answer still appears all at once. This trade-off is deliberate: a hosted fast model makes the wait short, and a guarded text is worth the wait.
- If the browser disconnects, the BFF frees the slot, but the orchestrator's run finishes on its own (a model call in flight is not cut). The cost of that run is still bounded by the request budget.
- The panel's async channel for queued jobs (P12) is not built: streaming covers the wait the person sees. A job id with a stream of its result can follow the same event types.
