# Observability and perceived latency: OpenTelemetry to Langfuse, streaming the work over SSE

<small>ADRs [0016](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0016-observability-otel-langfuse.md), [0022](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0022-streaming-sse-progress-not-tokens.md)</small>

!!! tip "See it on screen"
    [Observability with Langfuse](../observability.md) walks through real traces, part by part, with annotated screenshots.

## 1. The business problem
- **Seeing.** When an answer is slow, wrong or expensive, someone has to find out why. Without traces, "the agent is slow" is a guess.
- **Waiting.** A person staring at a spinner for 60 seconds assumes it is broken and asks again, which doubles the cost.
- **Privacy.** Telemetry is another copy of the conversation, and under LGPD it is processing too.

## 2. Technical context
- **The security trace** is returned with each answer (product data): which guardrail step did what, and what memory recalled. It was never a performance tool.
- **The answer** came back as one JSON body after the output guardrail.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| Vendor SDK tracing (Langfuse SDK) | Rich UI | Couples the code to one vendor |
| **OpenTelemetry spans with GenAI attributes, exported over OTLP to Langfuse** (chosen) | Vendor-neutral; the same spans reach AgentCore Observability | Two systems: the security trace and the telemetry |
| Stream tokens to the browser | The fastest first word | **The answer would be shown before the output guardrail ran** |
| **Stream the *work* (stages, tool names), and send the answer only after the guardrail** (chosen) | The person sees progress; the security guarantee is unchanged | No faster first word |

## 4. Decision and why
- **Tracing.**
    - OTLP to Langfuse, self-hosted locally. Strands emits GenAI spans (model calls with tokens, tool calls), and the gateway and the specialist add theirs.
    - `TRACE_CONTENT=off` keeps message text out of spans by default; `pseudonymized` lets pseudonymized text in.
    - The evals can attach their checks as Langfuse scores (`--trace`).
- **Streaming.**
    - `POST /api/chat/stream` returns Server-Sent Events of four kinds: `status` (checking_input, thinking, checking_answer), `tool_call` (name only), `trace`, and `final`.
    - **The answer text exists only in `final`, after the output guardrail.**
    - The BFF forwards a whitelist of fields per event.
    - The panel uses `fetch` with a stream reader, not `EventSource`, because EventSource is GET-only and the prompt must not go in a URL.
    - A disconnect frees the session slot.

## 5. Measured numbers
| What | Value |
|---|---|
| First traced run | found the p95 outlier at once: one list question fed 3,872 tokens of tool output to the second model call, 250 s on CPU (the input for the request budget) |
| Live streaming run | `inventory___get_item` shown after ~70 s; the final answer at 97 s |
| Guardrail judge cost visible in traces | ~3.6 s per checked text on CPU |

## 6. Failure modes
- **The Langfuse export is down:** spans are dropped, and requests are unaffected.
- **The browser disconnects mid-stream:** the BFF frees the slot, and the orchestrator finishes the run. The run's cost is still bounded by the budget.
- **The compose services do not export:** the private network has no route to the host (ADR 0010). An OTLP collector inside it is the fix.

## 7. On AWS
- AgentCore Observability: the same spans go to CloudWatch through the ADOT collector. No code change.
- The streaming contract already matches AgentCore Runtime: a generator becomes a `text/event-stream`.

## 8. How to tell it
- **30 seconds:** "OpenTelemetry spans to Langfuse, vendor-neutral, with message text off by default. I stream the agent's work (stages and tool names), not the tokens: the answer is shown only after the output guardrail, so streaming never shows unguarded text."
- **2 minutes:**
    - the two systems (the security trace for the user, telemetry for operators);
    - what a trace shows;
    - why not token streaming;
    - the event types;
    - POST plus a stream reader;
    - the disconnect handling.
- **Deep dive:**
    - the slot leak found in review (a client that disconnects before the stream starts), fixed with a releasing response;
    - the whitelist per event type.

## 9. Likely questions
- **"Doesn't streaming tokens give better UX?"** It gives a faster first word, and it shows text before it has been checked. Here a wrong or leaked sentence is worse than a wait. With a fast hosted model the wait is short anyway.
- **"What do you monitor in production for an agent?"**
    - latency p50 and p95 per stage;
    - tokens and cost per request and per persona;
    - tool-call counts and errors;
    - guardrail block rates and false positives;
    - budget stops;
    - breaker opens;
    - eval scores on sampled traces.
- **"Isn't telemetry a privacy risk?"** Yes. Content is off by default, and when it is on, the text is pseudonymized.

## 10. At scale
- An OTLP collector with tail sampling (keep the errors and the slow traces).
- SLOs per stage.
- Online eval scores on sampled traces.
- Alerting on budget stops and on the guardrail FPR.
- Token streaming only for content classes that pass an incremental guardrail.
