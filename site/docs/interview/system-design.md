# System design in 45 minutes, on a whiteboard

The project told the way a system design round runs: requirements first, then the smallest design that works, then the hard parts, each answered with something built and measured. The times are a budget, not a script.

## 0–5 min: clarify the problem

Ask before you draw:

- **Who asks:** analysts and supervisors in a supply-chain team, about stock, orders, suppliers, quality and procedures.
- **Which data:**
    - business tables: personal data in orders (customer CPF, driver CNH, plates, phones);
    - company documents: procedures, contracts;
    - Portuguese text.
- **Which actions:** reads, plus one write, the reorder, which costs real money.
- **Constraints:** LGPD (necessity, security, erasure on request), a target cloud (AWS AgentCore), no budget for a cloud account during development.
- **Scale:** tens of people, hundreds of questions a day. Latency matters less than correctness and privacy.

Say the boundary out loud: "The smallest system is one agent with read tools. I add a second agent only where a trust boundary needs it, and a write only behind a person."

## 5–15 min: the core design

```
browser ─ BFF (session cookie, holds client secrets)
            │  POST /api/chat/stream  (SSE)
            ▼
        orchestrator agent ── input guardrail ── pseudonymizer ── memory recall
            │  caller's token                │ model alias by data classification
            ├── MCP tools gateway (scope per tool, resolves pseudonyms at the edge)
            ├── A2A KB specialist (hybrid retrieval, read-only, quarantine)
            └── model gateway (LiteLLM) → local model or hosted model
        output guardrail ── re-pseudonymize ── final answer
```

The narration:

- The agent loop is the orchestrator's: a model with tools, and a budget per question.
- The tools sit behind a gateway, so authorization lives in one place.
- Documents are read by a separate, read-only agent, because they are untrusted input.
- The model is an alias behind a gateway.

Details: [Architecture](../architecture.md), [How it works](../how-it-works.md).

## 15–30 min: the hard parts (the interviewer picks; have all of them ready)

| If they ask about… | Say | Proof |
|---|---|---|
| Privacy | Actor-scoped pseudonyms. The model never sees a CPF. Erasure deletes one link. | [Privacy](../decisions/privacy.md) |
| Prompt injection | Heuristics, then a model judge in a cascade; quarantine for documents; the network has no route out; writes need a person. | [Guardrails](../decisions/guardrails.md), [Platform](../decisions/platform.md) |
| Agent going rogue | The caller's token, a scope per tool, human approval of writes, a budget per question. | [Tools and identity](../decisions/tools-and-identity.md), [Reliability](../decisions/reliability.md) |
| RAG quality | Hybrid BM25 + k-NN with RRF, measured per stage; the reranker behind the guardrail. | [Retrieval](../decisions/retrieval.md) |
| Memory | The AgentCore Memory shape; semantic recall; consolidation with an identifier guard. | [Memory](../decisions/memory.md) |
| Cost | A budget per question, routing by data, cost per persona from the gateway. | [Models](../decisions/models.md), [Business case](business-case.md) |
| Reliability | One retry layer with jitter, breakers, a local reserve model, idempotent writes. | [Reliability](../decisions/reliability.md) |

## 30–40 min: how you know it works, and how you run it

- **Evals.** Six suites on the production code, with gates that fail on any *new* failing case. Quote two numbers:
    - guardrail recall went from 0.61 to 0.95 with the cascade;
    - memory hit@1 went from 0.26 to 0.83.

    See [the numbers](numbers.md).
- **Observability:**
    - OpenTelemetry to Langfuse, with content off by default;
    - progress streamed over SSE, with the answer only after the output guardrail.
- **The move to AWS:**
    - Bedrock model and Bedrock Guardrails as adapters;
    - Terraform built from the same policy files;
    - the network policy checked as code.

## 40–45 min: trade-offs and what you would change

- **The small local model is slow:** 18 s at p50, over 5 minutes at p95 on a CPU. A hosted model fixes the latency, and the routing keeps confidential conversations local.
- **The guardrail judge costs about 3.6 s per text on CPU.** A trained classifier as a middle tier would cut that.
- **At scale:**
    - a vector index for memory;
    - a cross-encoder reranker;
    - shared breaker state;
    - virtual keys with budgets;
    - tail-sampled traces;
    - AgentCore Memory and a Bedrock Knowledge Base through the two remaining adapters.

## Mistakes this structure avoids

- Drawing boxes before asking which data is personal.
- Adding agents because it sounds agentic. Here there are two, and each is justified by a trust boundary.
- Saying "we'd add guardrails" without saying which, at what cost, measured how.
- Forgetting writes. The interesting failure of an agent is an action, not a sentence.
