# M10 · 04 — One question, one trace (backlog P02)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P02"`
- **Lab challenge:** —

## Context
The security trace said what each security layer did, and the evals said how well the system works on a dataset. Neither could answer "why did this answer take 40 s, and what did it do on the way?". P02 asked for OpenTelemetry spans across orchestrator, gateway and specialist, with tokens and latency, and proof that no CPF reaches a span. The decision is in [ADR 0016](../../adr/0016-observability-otel-langfuse.md).

## What was built
- `packages/security/.../telemetry.py`:
  - `setup_tracing`, which does nothing without an endpoint;
  - `ScrubbingSpanExporter`;
  - `TelemetrySettings`, with the content policy and the Langfuse Basic header;
  - `TraceContextMiddleware`, a pure ASGI middleware that continues a `traceparent`.
- `services/orchestrator/.../adapters/tracing.py`: `TracedAnswerQuestion`, which opens the `answer_question` span. It is wired inside `build_app`, and the A2A client injects `traceparent`.
- The kb-specialist and the tools-gateway call `setup_tracing`, and the specialist adds the middleware.
- `deploy/observability.compose.yaml`: Langfuse v3 with Postgres, ClickHouse, MinIO and Redis, in its own compose project, with its own volumes, on port 3100, using only images already on the machine. It runs with `make traces-up` and `make traces-down`, and `scripts/init-env.sh` generates its secrets.
- The evals: `make eval SUITE=agent TRACE=1` gives one trace per case and posts the case's checks as Langfuse scores (`supplychain.evals.langfuse`).

## How it works
1. A request reaches `/invocations`. `TracedAnswerQuestion` extracts any `traceparent` from the headers and opens `answer_question` (SERVER) with `session.id`, `user.id` (the OAuth client) and `langfuse.trace.name`.
2. The use case runs unchanged. Its security-trace events become span events (`security.prompt_attack`, `security.pii`, …), and `security.blocked` marks a refused request.
3. The Strands agent opens `invoke_agent`, then `execute_event_loop_cycle` → `chat` (with `gen_ai.usage.input_tokens` and `output_tokens`) → `execute_tool`.
4. The MCP client sends the context in `_meta`. On the gateway, the MCP SDK opens the server spans (`server/discover`, `tools/list`, `tools/call`) in the same trace.
5. `ask_knowledge_base` sends `traceparent` in the A2A HTTP request, and the specialist's middleware continues the trace.
6. Spans leave through a `BatchSpanProcessor`. Each one is copied with every string run through the anonymizer, then sent over OTLP/HTTP to Langfuse.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| OpenTelemetry in code, Langfuse as destination | Langfuse SDK decorators | Strands and MCP already emit OTel; the destination stays configuration (Langfuse, Jaeger, AgentCore). |
| Langfuse self-hosted, own project and volumes | Reuse another project's running Langfuse; Langfuse Cloud | No mixing of data between projects; nothing leaves the machine. |
| Content off by default, plus a scrubber on export | Trust the pseudonymization; scrubber only | Two independent layers. The scrubber catches identifiers, and the redaction also hides names, which no regex catches. |
| Span in an adapter around the use case | OpenTelemetry calls inside `AnswerQuestion` | The application layer stays framework-free, as the import contracts require. |
| Scores on the eval trace | A separate eval dashboard | A failing check opens directly on the run that failed, with its model calls and tools. |

## Results (2026-12-17)
- A full agent run (`qwen2.5:3b`, 20 cases) was traced into Langfuse. Each case is one trace named `eval ag-NN`, in session `eval-ollama/qwen2.5:3b`, with about 13 observations: `invoke_agent`, the `chat` generations with input tokens (about 1,300 per call), the `execute_tool` spans, and the gateway's `server/discover`, `tools/list` and `tools/call`. The checks arrive as scores on each trace.
- **The first trace already paid for itself.** The run's p95 was 254 s, against a p50 of 22 s. Sorting traces by latency pointed to `ag-08` ("Liste os pedidos com status returned"): the tool answered in 0.2 s, but the second `chat` generation received **3,872 input tokens** (the whole list of orders) and spent 250 s reading them on CPU. That is input to P05 (a token budget per request) and to the tools' data minimisation (pagination, fewer fields). Without the trace it would have read as "the model is slow sometimes".
- This run had Langfuse competing for CPU (task success 0.80). The reference agent report in `evals/reports/` stays the uncontended run.
- The tree made one cost visible: every question opens a new MCP session (`server/discover` + `tools/list`) before its first tool call. That cost is recorded for P06 and P12.
- An unreachable OTLP endpoint does not slow requests: 50 spans in under 0.5 s.

## Problems and fixes
- **The first test of the scrubber proved nothing.** With the scrubber disabled it still passed, because Strands' redaction had already removed the content. A second test turns content on (`OTEL_SEMCONV_STABILITY_OPT_IN` empty, Strands' tracer singleton reset) and requires `[CPF]` in the export. It fails without the scrubber and passes with it.
- **Scores looked missing.** The v1 list endpoint lags behind ingestion; the v2 endpoint showed them, and the traces were there.
- **A trace with no name** was the case still running: Langfuse takes the name from the root span, which is exported last.
- Langfuse logs a Redis AUTH warning (the image sends a password the local Redis does not require). It is harmless, and the same as in the other local Langfuse.

## Verification
- `packages/security/tests/unit/test_telemetry.py`: scrubbing of attributes, events and status; no exporter without an endpoint; the Basic header; the content policy; the middleware continuing a trace and ignoring malformed headers; an unreachable backend.
- `tools/evals/tests/test_tracing_end_to_end.py`: one `trace_id` across `answer_question`, `invoke_agent`, `chat`, `execute_tool` and the gateway's MCP server span; a blocked input as a span event with no `chat` span; no CPF with content off; `[CPF]` and no CPF with content on.
- `tools/evals/tests/test_langfuse_scores.py`, `test_observability_compose.py`; `services/orchestrator/tests/adapters/test_kb_client.py::test_a2a_client_sends_traceparent_inside_an_active_span`.
- A manual run: `make traces-up`, then `make eval SUITE=agent TRACE=1`, then the Langfuse API (`/api/public/traces`, `/api/public/v2/scores`).

## Files
- `packages/security/src/supplychain/security/telemetry.py`; `services/orchestrator/.../adapters/{tracing,agentcore_app,kb_client}.py`, `main.py`; `services/kb-specialist/.../main.py`; `services/tools-gateway/.../main.py`.
- `deploy/observability.compose.yaml`, `scripts/init-env.sh`, `.env.example`, `Makefile`.
- `tools/evals/src/supplychain/evals/{langfuse,__main__}.py`, `suites/agent.py`, and tests.
