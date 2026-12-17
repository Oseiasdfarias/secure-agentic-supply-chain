# M10 · 08 — Retry what can recover, cut off what keeps failing (backlog P06)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P06"`
- **Lab challenge:** —

## Context
Any failure below the use case became "agent unavailable" at once. Meanwhile Strands quietly retried throttled model calls with waits of up to 240 s. P06 asked for retries with backoff, a circuit breaker per dependency, a reserve model and explicit degradation, all visible in the trace. The decision is in [ADR 0020](../../adr/0020-resilience-retry-breaker-fallback.md).

## What was built
- **`application/resilience.py`, pure policies with no I/O:**
  - `Backoff`, with full jitter;
  - `CircuitBreaker`: closed, open, half-open with a single trial; thread-safe;
  - `Breakers`, one per dependency;
  - `is_transient`, which walks causes, contexts and exception groups;
  - `transient_failure`, which decides from the HTTP statuses when a client hides them;
  - a context-variable event recorder.
- **`adapters/resilient_model.py`:** `ResilientModel` retries a model until its first event, then falls back to a local reserve. Every step is recorded.
- **`adapters/mcp_transport.py`:** the MCP transport, with a note of each POST status.
- **`StrandsChatAgent`:** opens the MCP session with retry, behind the gateway breaker, and turns off Strands' own retry.
- **`ask_knowledge_base`:** runs behind its breaker, degrades with an instruction to the model, and records a `degraded` event.
- **`AnswerQuestion`:** copies the events into the trace and appends a fixed notice to a degraded answer.
- **Wiring:** `RETRY_*`, `BREAKER_*` and `OLLAMA_FALLBACK_MODEL`.
- **Panel:** the new actions show as warnings.

## Tests
- **Policies:**
  - 4xx versus 5xx;
  - wrapped network errors;
  - a 401 inside an exception group wins;
  - jitter bounds;
  - breaker transitions;
  - one trial while half-open, with 8 threads.
- **Model:**
  - a 503 then success gives one retry;
  - a 400 neither retries nor falls back;
  - the reserve answers after the retries run out;
  - nothing is replayed after the first event;
  - an open circuit skips the primary.
  - A real Strands agent loses its primary on the second call, and the reserve finishes.
- **Gateway, real server behind an ASGI wrapper:**
  - 503s are retried and traced;
  - a 401 is not retried and the breaker stays closed;
  - an open circuit fails without a single request.
- **Specialist:**
  - a degraded answer carries the notice and the event;
  - an open circuit skips the call.

## Problems and fixes
- **The MCP client masks HTTP statuses.** A busy gateway (503) and a refused token (401) both arrive as `MCPError(-32603)`, so classifying the exception retried the 401 too. Fix: a transport with a response hook that keeps the status of each POST, and a pure function that decides from those statuses.
- **One session start sends several POSTs.** The first test counted requests and expected one per attempt. It now asserts on the recorded retry events.
- **Starting the session twice.** After moving the session start into the retry loop, the old `with client:` called `start()` again. Replaced by `try` / `finally: stop`.

- **Code review, two findings, both fixed test first.**
  - With no HTTP status at all, the failure was assumed transient, so a bad URL would have been retried and could open the circuit. Now the error decides.
  - A half-open trial that was cancelled, for example by the budget's timer, left the breaker refusing everything forever. Every call site now releases the trial in a `finally`.

## What I would say in an interview
- **Retry vs breaker:** a blip vs an outage. The breaker protects the dependency and the user's wait.
- Retry only what can change. A 4xx is a decision, not a failure.
- Jitter, or the retries arrive as a herd.
- Never replay a stream the caller has already seen.
- A fallback model is a data-flow decision, not only an availability one: here it stays local until routing by classification exists (P11).
