# P06 Resilience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Transient failures of the model, the tools gateway and the knowledge-base specialist are retried with backoff and jitter. A dependency that keeps failing is cut off by a circuit breaker. A reserve model takes over from the primary, and losing the specialist degrades the answer explicitly. Each of these shows in the security trace.

**Architecture:**
- **Application layer (pure, no I/O, injectable clock, sleep and random):**
  - `Backoff`;
  - `CircuitBreaker`;
  - `Breakers` (one per dependency);
  - `is_transient`, which walks the exception chain;
  - a contextvar recorder, so adapters can add trace events to the current request.
- **Adapters apply the policies:**
  - `ResilientModel`, a Strands `Model` wrapper, retries before the first streamed event and then falls back to the reserve;
  - `StrandsChatAgent` retries opening the MCP session, behind the gateway breaker;
  - `kb_tool` runs behind the knowledge-base breaker.

  Strands' own `ModelRetryStrategy` is turned off: it retries only throttling, without jitter, with waits up to 240 s.

**Tech stack:** Python 3.13, Strands 1.68, pytest. Master plan: docs/superpowers/plans/2026-12-16-backlog-local-e-site-de-estudo.md, Phase 6.

## Global constraints
- Retry only transient failures: timeouts, connection errors, 429 and 5xx. Never retry 4xx.
- Defaults: 3 attempts, full jitter (`uniform(0, min(cap, base·2^n))`), base 0.5 s, cap 4 s. Breaker: 5 consecutive failures open it, 30 s until half-open.
- The reserve model must be local (Ollama) until P11 adds routing by data classification.
- A degraded answer says so in plain words, and the sentence is added by the application, not left to the model.
- Trace events carry dependency names and counts only. No prompt, no values.

## Review focus
1. The primary model fails mid-loop (second model call), the reserve takes over, and the trace records the switch.
2. A failure after the first streamed event is not retried: replaying a half-streamed answer would duplicate text.
3. A 401 or 403 from the gateway or the model is not retried and does not trip the breaker into hiding an auth error.
4. A half-open breaker admits one trial call; concurrent calls during the trial are refused.
5. Retries never outlast the request budget (the WallClock still cancels at 300 s).

### Task 1: Policies in `application/resilience.py`
- `Backoff(attempts=3, base_s=0.5, cap_s=4.0).delay(retry: int, rand: Callable[[], float]) -> float`.
- `CircuitBreaker(failure_threshold=5, reset_after_s=30, clock=time.monotonic)` with `allow() -> bool`, `success()`, `failure()` and `state` (`closed`, `open`, `half_open`); thread-safe.
- `Breakers(factory)`, with `.get(name)`.
- `CircuitOpenError(dependency)`.
- `is_transient(exc) -> bool`, which walks `__cause__`, `__context__` and exception groups. A 4xx anywhere makes it False. Timeouts, connection errors, 429 and 5xx make it True.
- `record(event)` and `collect_events()`, a contextvar recorder.
- Tests (`tests/unit/test_resilience.py`):
  - no retry on 4xx, a retry on 503;
  - the jitter stays within `[0, min(cap, base·2^n)]`;
  - the breaker goes closed → open → half-open → closed, and back to open on a failed trial;
  - the half-open state admits a single trial.

### Task 2: `ResilientModel` (`adapters/resilient_model.py`)
- `ResilientModel(primary: tuple[str, Model], fallback: tuple[str, Model] | None, backoff, breakers, sleep=asyncio.sleep, rand=random.random)`.
- `stream` retries until the first event arrives, then passes the rest through.
- On transient exhaustion, or when the primary's breaker is open, it uses the fallback.
- Events: `TraceEvent("model", "retried", "<name> attempt k")`, `TraceEvent("model", "fallback", "<primary> → <fallback>")`, `TraceEvent("model", "circuit_open", "<name>")`.
- Tests:
  - a 503 then success gives one retry;
  - a 400 propagates at once;
  - the primary fails on its second call, the reserve answers, and the agent's answer completes with a `fallback` event (Review focus 1);
  - a failure after the first event is not retried (Review focus 2).

### Task 3: Gateway session and knowledge base
- `StrandsChatAgent` opens the MCP session with retry, behind the `gateway` breaker. If the breaker is open, it raises `CircuitOpenError`, which becomes `AgentUnavailableError` (fail fast).
- `kb_tool`, behind the `knowledge_base` breaker: when the circuit is open, or after a failure, it records `TraceEvent("knowledge_base", "degraded", …)` and returns the unavailable message.
- `AnswerQuestion` adds a fixed notice to an answer whose trace has a `degraded` event, and copies the recorded events into the trace.
- Tests:
  - the gateway is down twice and then up: the answer arrives with a `gateway retried` event;
  - the specialist is down: the answer has the notice and a `degraded` event;
  - an open breaker skips the specialist call entirely;
  - a gateway 401 is not retried (Review focus 3).

### Task 4: Wiring, panel and docs
- Settings: `retry_attempts`, `retry_base_seconds`, `retry_cap_seconds`, `breaker_failures`, `breaker_reset_seconds`, `ollama_fallback_model` (empty means no reserve).
- Panel `tone`: `retried` and `fallback` are warn, `degraded` and `circuit_open` are warn.
- ADR 0020, journal M10 · 08, backlog P06 marked done, the gate, a low-effort review, then commit and push.
