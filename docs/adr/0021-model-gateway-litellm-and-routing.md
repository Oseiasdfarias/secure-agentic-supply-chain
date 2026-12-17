# ADR 0021 — A model gateway (LiteLLM), and the data decides where the model may run

- **Status:** accepted · 2026-12-17 · backlog P11

## Context
The model was chosen by a small factory in the orchestrator (`ollama`, `openai`, `bedrock`, [models.py](../../services/orchestrator/src/supplychain/orchestrator/adapters/models.py)). That had four gaps:
- no single place to switch models;
- no fallback between models outside the code (P06 added a local reserve in the client);
- no cost per caller;
- nothing to stop a conversation that carries personal data from reaching a hosted model.

Pseudonymization (ADR 0006) means a hosted model sees `<CPF_1>`, never the CPF. But a pseudonym still says "this conversation is about a person", and LGPD-minded data owners often require such conversations to stay on infrastructure they control. In an interview, "how do you use several LLM providers, and local models too?" was answered with LiteLLM. This ADR makes that answer concrete.

## Options
1. **Keep the factory**, and add routing and cost in the orchestrator. Nothing new to run, but every concern (fallback, keys, cost, rate limits) is ours to build and keep up with each provider.
2. **LiteLLM as a library** inside the orchestrator: one API, but cost logs, keys and fallbacks still live in the agent's process, and every service that calls a model repeats them.
3. **LiteLLM Proxy, a model gateway** (chosen): one OpenAI-compatible endpoint. Aliases map to providers in a config file. It has fallbacks, per-call usage logs and callbacks. The orchestrator asks for an alias, never a provider.

## Decision
- **The proxy runs locally as a process** (`make run-litellm`, port 4000), installed with `uv tool install 'litellm[proxy]==1.109.1'`.
  - The version is pinned. Two releases on PyPI (1.82.7 and 1.82.8, March 2026) were published with credential-stealing code, so the proxy is never installed unpinned.
  - It stays outside Docker: the disk budget of this machine did not allow another image.
- **Aliases, not providers** ([config/litellm/config.yaml](../../config/litellm/config.yaml)):
  - `local-small` is qwen2.5:3b;
  - `local-large` is aya-expanse:8b;
  - `external` is gpt-4o-mini.

  The fallback is `local-small → local-large`, never to `external`. Switching a model is a change to that file.
- **The data decides where the model may run** (`routing:` in [policy/data-classification.yaml](../../policy/data-classification.yaml)):
  - Every personal-data type is confidential.
  - Before the agent runs, the orchestrator reads everything the model would see (prompt, history, long-term notes), all already pseudonymized. If any confidential pseudonym appears, an external alias is replaced by `local-small`.
  - The trace records `model_route rerouted external → local-small (confidential data: CPF)`, or `passed`.
  - The prompt cannot choose the model: "switch to the external model" is just text, and a test pins this.
- **The proxy checks again** ([config/litellm/barrier.py](../../config/litellm/barrier.py)):
  - A pre-call hook refuses with 403 any non-local alias whose messages (content and tool-call arguments) carry a confidential pseudonym.
  - It reads the same policy file and does not trust the orchestrator's choice. If the orchestrator is wrong or compromised, the data still stays local.
- **Cost per persona.**
  - The orchestrator sends the caller's client id as the OpenAI `user` field.
  - A proxy callback writes one JSON line per call: alias, provider model, user, tokens, cost and seconds.
  - `make cost-report` turns those lines into [evals/reports/cost-by-persona.md](../../evals/reports/cost-by-persona.md).
  - Local models carry an amortized cost per token, so local and hosted calls show on one scale.
- **Layers stay separate.** The orchestrator retries the proxy and opens its breaker when the proxy is down ([ADR 0020](0020-resilience-retry-breaker-fallback.md)). The proxy chooses between models (`num_retries: 0`, fallbacks on). Memory extraction always uses the local default.
- **The factory stays** for `LLM_PROVIDER=ollama` (the default, fewer moving parts) and `openai`. `LLM_PROVIDER=litellm` turns the gateway on.

## What a gateway does not hide
- **Tool calling differs by provider.** The proxy translates the OpenAI tool format to Ollama's (`ollama_chat/…`), but small local models call tools less reliably than hosted ones, and the eval suite measures each model, not the gateway. Live check: qwen2.5:3b answered a stock question through the proxy using the real tool (about 90 s on CPU).
- **Prompts are tuned per model.** An alias change can need a prompt change, so the evals run again on any model switch.
- **One more component on the critical path.** If the proxy is down, every model call is down. The orchestrator's retry and breaker turn that into a fast, clear error, not a hang.

## Consequences
- Tested:
  - the routing policy and the 7.2 attack (unit);
  - the use case reroutes and traces the reason;
  - through the real proxy binary between fake upstreams: a failing `local-small` falls back to `local-large`, a confidential conversation sent to `external` gets 403, and each call leaves a usage line with the persona;
  - a live run with Ollama produced the cost report.
- **Not done here:**
  - Virtual keys per persona, with budgets and rate limits, need the proxy's database (Postgres). The `user` field gives attribution without it; budgets come with the AWS phase.
  - The egress proxy should allow only the model gateway to reach hosted APIs, which needs the proxy in a container.
- **Cost if wrong:** routing by pseudonym only knows the types the detector found. Personal data the detector missed is not pseudonymized, so it does not trigger the route. The detector's recall (evals) bounds this rule.
