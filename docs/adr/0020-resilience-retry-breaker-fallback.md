# ADR 0020 — Retry what can recover, cut off what keeps failing, and say when an answer is degraded

- **Status:** accepted · 2026-12-17 · backlog P06

## Context
Any failure of the model, the tools gateway or the knowledge-base specialist became "agent unavailable" at once. A local model that is still loading, a gateway that restarts, or one dropped connection cost the user the whole question. The opposite failure was also possible. Strands retries throttled model calls by itself, six times, with delays of 4 s to 240 s and no jitter. That alone can use up the 300 s request budget ([ADR 0017](0017-request-budget.md)), and it never retries a timeout or a 503.

## Decision
- **One retry policy, owned by the project.** Strands' `ModelRetryStrategy` is turned off (`retry_strategy=None`). Retries live in three places, each in one adapter:

  | Dependency | Where | Retried | Breaker | When it gives up |
  |---|---|---|---|---|
  | Model | `ResilientModel`, a Strands `Model` wrapper | until the first streamed event | `model:<name>` | the local reserve model takes over |
  | Tools gateway | opening the MCP session | yes | `gateway` | fail fast: "agent unavailable" |
  | Knowledge-base specialist | `ask_knowledge_base` tool | no (one call runs its own model for minutes; a retry doubles the wait) | `knowledge_base` | degraded answer, with a notice |

- **Only transient failures are retried:** timeouts, dropped connections, 429 and 5xx. A 4xx anywhere in the exception chain stops the retry. A refused token fails the same way every time, and a retry would turn a clear 401 into a slow, vague error. A 4xx also counts as a *success* for the breaker: the service answered, so it is up.
- **The MCP client hides the HTTP status.** It reports a 503 and a 401 as the same `MCPError(-32603)`. The gateway session is therefore opened over a transport that notes the status of every POST, and the decision is taken from those statuses. No answer at all (refused, reset, timed out) counts as transient.
- **Full jitter:** the wait before retry *n* is `uniform(0, min(cap, base·2^n))`, with base 0.5 s, cap 4 s and 3 attempts. Without jitter, clients that failed together retry together, and a gateway that is just recovering gets the same spike again.
- **Circuit breaker per dependency.** It opens after 5 consecutive failures and stays open for 30 s. Then it is half-open and admits exactly **one** trial call; concurrent calls are refused until the trial ends. The breakers are shared by every request of the process. That is the point: the twentieth user should not wait 3 × 120 s for a model the first nineteen already found dead.
- **Never replay a half-streamed answer.** The model is retried only until its first event arrives. After that the agent has already seen part of the text or a tool call, and a replay would duplicate it.
- **The reserve model is local.** `OLLAMA_FALLBACK_MODEL` (for example `aya-expanse:8b`) is another Ollama model, so a fallback never sends data out. An external reserve must respect the data classification, and that arrives with P11 (LiteLLM routing). A 4xx from the primary (a wrong model name) does not fall back: it is a configuration error and must surface.
- **Degradation is explicit and not left to the model.**
  - Without the specialist, the tool tells the model to answer with the other tools and to say that the documents were not consulted.
  - The application also appends a fixed notice to the answer.
  - A 3B model may ignore an instruction, but the notice is always there.
- **Everything shows in the security trace.** `model retried`, `model fallback`, `model circuit_open`, `gateway retried`, `gateway circuit_open` and `knowledge_base degraded` carry dependency names and attempt numbers, never content. The adapters record them through a context variable that the use case reads. Strands runs the agent in a worker thread with a copy of the context, so the events reach the request's trace without being passed through every layer. The panel shows them as warnings.

## Consequences
- A dropped connection, a busy gateway or a model that is still loading costs a few seconds, not the question.
- A dead dependency is detected once per 30 s, not once per request.
- Tested with injected failures (`test_resilience*.py`, `test_resilient_model.py`, `test_degradation.py`):
  - the real Strands agent loses its primary model mid-loop, and the reserve finishes the answer;
  - the real gateway answers 503 and then works;
  - a 401 is never retried.
- **Cost if wrong:** retries add latency to a request that will fail anyway; three slow attempts could add up to more than the 300 s budget, but the budget's wall clock still stops the request at 300 s. A breaker per process does not share state across replicas. On AWS, each AgentCore session has its own process, so a shared breaker would need Valkey or DynamoDB. Here that is deliberately left out.

## In an interview
- **Retry vs breaker:** retry handles a blip, the breaker handles an outage. Without the breaker, retries multiply the load on a service that is already down.
- **Jitter:** the thundering-herd answer.
- **Idempotency** ([ADR 0019](0019-async-execution-and-idempotency.md)) is what makes retrying a tool call that writes safe.
- **Fallback with data classification:** the reserve may be another model, but never a less trusted place for the data.
