# ADR 0016 — Observability: OpenTelemetry for collection, Langfuse as the local destination

- **Status:** accepted · 2026-12-17 · backlog P02

## Context
The security trace ([ADR 0007](0007-guardrails-and-security-trace.md)) shows what each security layer did, and the logs carry no personal data. Neither answers the operational questions an agent raises in production: why did this answer take 40 seconds, how many model calls and tokens did it use, which tool was slow, and did the knowledge-base specialist run. The P01 evals measure quality offline, but a result there is not tied to what happened inside the run.

Strands already emits OpenTelemetry spans that follow the GenAI conventions (`invoke_agent`, `chat`, `execute_tool`, with `gen_ai.usage.*`). The MCP SDK 2.3 propagates trace context in `_meta` and opens server spans on its own. AgentCore Observability ingests OpenTelemetry. What was missing was the setup, a destination, the A2A hop, and a guarantee that no personal data leaves in a span.

## Options
| Option | For | Against |
|---|---|---|
| **Langfuse v3, self-hosted** (chosen as destination) | LLM-specific: generations with tokens and cost, sessions, users, scores on traces, prompt management; takes OTLP | Heavy stack: Postgres, ClickHouse, MinIO, Redis, web, worker |
| Jaeger | One binary, generic trace view | No notion of tokens, cost, sessions or scores; its image is not on this machine |
| Arize Phoenix | LLM-focused, single process | Another `pip` stack; weaker session and score model |
| Langfuse Cloud | Nothing to run | Traces leave the machine: a privacy (LGPD) decision, and against the local-only rule |
| A vendor SDK (Langfuse decorators) | Less code | Instrumentation tied to one vendor; it duplicates what Strands already emits |

## Decision
- **The code speaks only OpenTelemetry.** `supplychain.security.telemetry.setup_tracing(service, settings)` is called by the three services. Without an endpoint it does nothing: no exporter, no cost. Moving to Jaeger, Tempo or AgentCore Observability means changing `OTEL_EXPORTER_OTLP_ENDPOINT` and the headers, not the code.
- **Locally, Langfuse v3** runs in `deploy/observability.compose.yaml`:
  - a separate compose project (`sc-observability`) with its own volumes, on port 3100, bound to loopback;
  - only images already on the machine are used, because Docker's disk is below the 20 GB floor;
  - secrets are generated into `.env` by `scripts/init-env.sh`;
  - the services build the `Authorization: Basic` header from the two project keys.

  It starts and stops with `make traces-up` and `make traces-down`, because it needs 2 to 3 GB of RAM next to Ollama.
- **One trace per question.**
  - `TracedAnswerQuestion`, an adapter with the use case's signature, opens the `answer_question` span. It continues an inbound `traceparent`, sets `session.id` and `user.id` (the OAuth client, a persona and not a person), and records each security-trace event as a span event `security.<layer>`.
  - Strands' spans nest under it, and MCP carries the context to the gateway.
  - For A2A, the client injects `traceparent` and the specialist's `TraceContextMiddleware` (pure ASGI) continues it. A malformed header starts a new trace and never fails the call.
  - The application layer does not import OpenTelemetry.
- **Personal data, two layers:**
  1. **Content stays out by default** (`TRACE_CONTENT=off`). Strands' own redaction is switched on (`gen_ai_unredacted_attributes=` with an empty allow-list), so prompts, answers and tool arguments become `<redacted>`. `pseudonymized` lets the text in, and that text is already pseudonymized, since the model never sees more.
  2. **Every exported span is a scrubbed copy.** `ScrubbingSpanExporter` runs the log anonymizer's regexes over every string attribute, event attribute and status message. A test turns content on, has the model pass a real CPF as a tool argument, and requires `[CPF]`, never the CPF, in the export. With the scrubber disabled, that test fails.
- **Quality and cost on the same screen.** `make eval SUITE=agent TRACE=1` wraps each case in an `eval <id>` trace and posts its checks (`task_success`, `tools`, `args`, `answer`, `privacy`, …) as Langfuse scores on that trace. A failing case opens directly on the run that failed.
- **Export never blocks a request.** A `BatchSpanProcessor` sends spans from a background thread with a 5 s timeout. A test sends 50 spans to an unreachable endpoint in under 0.5 s.

## Consequences
- A question can now be read as a tree: the guardrail and PII events, the agent, each model call with its tokens, each tool call, the MCP request on the gateway, and the specialist. The first traced run found the p95 outlier at once: one list question fed 3,872 tokens of tool output to the second model call, which took 250 s on CPU (input for P05). It also showed that every question pays an MCP `server/discover` and a `tools/list` before the first tool call: one connection per question, a cost to discuss in P06 and P12.
- The Strands spans count tokens. Langfuse shows a cost only for models it has a price for, so local Ollama models show tokens and a cost of 0. The cost per persona comes with P11.
- Two observability systems coexist on purpose. The security trace goes back to the caller with the answer, as product data. OpenTelemetry goes to operators, as telemetry.
- The compose stack's own services do not export: the internal network has no route to the host ([ADR 0010](0010-network-isolation.md)). Traces come from the services run on the host and from the evals. Adding an OTLP collector inside the private network is the step for a full containerized setup.
- **On AWS** the same spans go to AgentCore Observability (CloudWatch, through the ADOT collector), with the GenAI attributes it understands. Nothing in the code changes.
