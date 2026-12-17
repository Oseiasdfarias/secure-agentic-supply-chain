# M10 · 10 — Streaming the work, not the words (backlog P07)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P07"`
- **Lab challenge:** —

## Context
The panel showed a spinner for the whole answer, often over a minute with the local model. P07 streams what the agent is doing. The answer text still leaves once, after the output guardrail. The decision, and why SSE rather than WebSocket, is in [ADR 0022](../../adr/0022-streaming-sse-progress-not-tokens.md).

## What was built
- **Orchestrator:**
  - `application/progress.py`: a sink in a context variable, with `emit(kind, data)` and `streaming(sink)`.
  - `AnswerQuestion` emits a `status` per stage and every trace event as it happens.
  - `ProgressHooks` emits `tool_call` with the tool's name, and skips a call the budget cancelled.
  - The AgentCore entrypoint returns a generator for `"stream": true`. It always ends in one `final`, carrying `stopped` when the budget ended the run.
- **BFF:**
  - `HttpOrchestrator.ask_stream` reads the SSE, and also reads a plain JSON refusal.
  - `Chat.stream` lets through only a whitelist of types and fields, and always ends in a `final`.
  - `POST /api/chat/stream` holds the per-session slot until the stream ends.
- **Panel:** `stream.ts` (`parseSse`, `chatStream`, `progress`, `stageLabel`). The working bubble shows the stage and the tools; the trace panel shows the live trace until the answer arrives.

## How it was checked
- Unit tests:
  - the stages come in order, and the streamed trace equals the final trace;
  - neither the answer text nor a blocked answer appears in any progress event;
  - a blocked question stops before `thinking`;
  - a budget stop is reported.
- Entrypoint tests: SSE ending in one `final`; errors and unexpected failures as a `final` with a safe message; budget `stopped`.
- BFF tests:
  - 8.1: events in order, ending in `final`;
  - 8.2: an invented `model_token`, tool arguments and extra fields never cross;
  - 8.3: a budget stop reaches the panel with its reason;
  - a broken stream ends in a `final` error and frees the slot.
- Panel tests (vitest, 8.4): chunked parsing, a refusal before the stream, a stream cut before its `final`, a network failure, and the live-state fold.

## What I learned
- "Streaming" in an agent with an output guardrail means streaming the steps. Streaming tokens would make the guardrail advisory.
- A whitelist at the BFF is cheaper than reviewing every new event kind upstream. Anything not listed simply does not cross.
- `EventSource` is GET-only. A question in a URL ends up in logs, so the panel uses `fetch` and reads the body stream.

## Interview angle
"How does the frontend talk to the backend while the agent works?"
- The browser sends a POST and gets back Server-Sent Events.
- Why SSE: the flow is one-way, it is plain HTTP, and it keeps the same auth and limits.
- What streams: the stage, the tools by name, and the security trace.
- The answer comes last, after the output guardrail. Streaming tokens would let a blocked sentence reach the screen before the block.
