# Reliability and cost control: a request budget, retries with a breaker, idempotent tools

<small>ADRs [0017](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0017-request-budget.md), [0019](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0019-async-execution-and-idempotency.md), [0020](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0020-resilience-retry-breaker-fallback.md), [0028](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0028-task-claims-and-fencing.md)</small>

## 1. The business problem
An agent loop has no natural end:

- a confused model can call tools forever;
- one question can burn a day of tokens;
- a retry after a timeout can place the same reorder twice;
- when the model provider has an outage, every question fails at once.

These are OWASP LLM10 (unbounded consumption) and plain distributed-systems failures.

## 2. Technical context
The agent loop is Strands' event loop. Tool calls go over MCP to the gateway, and model calls go to Ollama, a hosted API or the LiteLLM proxy.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| A timeout on the HTTP request | Trivial | Does not stop a loop of cheap calls; no token ceiling |
| **A budget per question: tool calls, tokens, wall clock** (chosen) | A ceiling independent of model behaviour | The limits are product decisions to tune |
| Retries everywhere (SDK defaults) | Free | Layers multiply: botocore × Strands × the app |
| **One retry layer with jitter, plus a breaker per dependency, plus a local reserve model** (chosen) | A blip costs seconds; an outage is detected once per 30 s | Per-process breaker state |
| **An idempotency key per question for writes** (chosen) | A re-run creates one pending reorder | A key store with a TTL |

## 4. Decision and why
- **The budget** is enforced by hooks inside the agent loop (`BudgetHooks`), across the whole loop:
    - at most 8 tool calls, 12,000 tokens and 300 s per question (defaults, set in the environment);
    - past a limit, the next tool call is cancelled, and the answer says the question was stopped and should be narrowed;
    - the defaults sit well above legitimate eval cases (about 1,300 input tokens per call, at most two tool calls).
- **Resilience.**
    - `ResilientModel` retries **transient** errors only: timeouts, 429, 5xx, `ModelThrottledException`. A 4xx is never retried.
    - Backoff is exponential with full jitter.
    - A circuit breaker per dependency opens after 5 failures, for 30 s.
    - The reserve model is always **local**, so a fallback never sends data somewhere less trusted.
    - The SDKs' own retries are switched off (`retry_strategy=None`, botocore `total_max_attempts=1`).
- **Idempotency.**
    - Each question gets a request key, sent with every tool call.
    - The gateway stores key + tool + arguments → result for 7 days, so a retried write returns the first result.
    - With that in place, async execution through a queue and a worker needs no change to the agent.
- **One owner per session (ADR 0028).** A worker claims the session (a 120 s lease renewed while it works), and every result it stores is fenced by the claim's token, which rises with each new owner. A worker that stalls and wakes up late writes nothing. Measured: 1000 rounds of 8 workers, 0 with two owners; 200 late writes, 0 accepted.

## 5. Measured numbers
| What | Value |
|---|---|
| Legitimate eval cases | ≤ 2 tool calls, ~1,300 input tokens per model call |
| First wall-clock default (180 s) | cut a legitimate CPU case, raised to 300 s |
| Fault tests | the primary model dies mid-loop and the reserve finishes; the gateway answers 503 and then works; a 401 is never retried |
| Agent p50 / p95, qwen2.5:3b on CPU | 17.8 s / 329 s |

## 6. Failure modes
- **Retries inside a request that will fail anyway** add latency. The budget's wall clock still stops it at 300 s.
- **Breaker state is per process.** Replicas each learn about an outage on their own.
- **Key reuse:** a client that reuses one key for a different question with the same arguments within 7 days gets the first result. Keys are generated per question, so this does not happen in practice.

## 7. On AWS
- The same hooks run inside AgentCore Runtime.
- Bedrock adds per-account quotas, and the model gateway adds per-key budgets: three layers (request, key, account) with different jobs.
- The idempotency store becomes DynamoDB with a TTL.

## 8. How to tell it
- **30 seconds:** "Every question has a budget of tool calls, tokens and seconds, enforced inside the agent loop. One retry layer with jitter, a breaker per dependency, and a local reserve model. Writes carry an idempotency key, so a retry never orders twice."
- **2 minutes:**
    - OWASP LLM10;
    - why limits sit in the loop, not on HTTP;
    - transient vs permanent errors;
    - retry vs breaker;
    - why there is only one retry layer;
    - idempotency as the precondition for retrying writes and for async execution.
- **Deep dive:**
    - the budget hit a legitimate case at 180 s (limits are product decisions);
    - the fallback respects data classification;
    - the key store's TTL.

## 9. Likely questions
- **"How do you stop an agent from looping?"** Use a hard budget in the loop (tool calls, tokens, time), a clear stop message, and evals that track the mean number of tool calls.
- **"Retry and circuit breaker: what is the difference?"** A retry handles a blip; a breaker handles an outage. Without the breaker, retries multiply load on a service that is already down.
- **"How do you make tool calls safe to retry?"** With an idempotency key per logical operation, stored with its result, so a write runs once.

## 10. At scale
- A shared breaker state (Redis).
- Adaptive concurrency.
- Per-tenant budgets.
- Async jobs with a status stream for long questions.
- Cost alerts per persona from the gateway's usage log.
