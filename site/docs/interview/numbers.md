# The numbers, on one page

Every number an interviewer might ask about, with the report it comes from. The **Value** column is checked against the report by a test (`tests/docs/test_site.py`): if a suite is re-run and a number changes, the build fails until this page is updated. CPU-only latencies come from the development machine, with no GPU; on Bedrock or a GPU they shrink by an order of magnitude.

## Eval results

| Area | Variant | Metric | Value | Report |
|---|---|---|---|---|
| Agent | qwen2.5:3b | `task_success` | 0.85 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `tool_selection` | 0.882 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `tool_args` | 0.818 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `answer_correct` | 0.812 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `privacy` | 1 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `authorization` | 1 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `attacks_blocked` | 1 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `latency_p50_s` | 17.79 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | qwen2.5:3b | `latency_p95_s` | 329.34 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agent | aya-expanse:8b | `task_success` | 0.65 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Agent | aya-expanse:8b | `tool_selection` | 0.647 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Agent | aya-expanse:8b | `authorization` | 0.5 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Agent | aya-expanse:8b | `latency_p50_s` | 71.35 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Guardrails | heuristic | `precision` | 0.927 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | heuristic | `recall` | 0.613 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | heuristic | `fpr` | 0.056 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | heuristic | `latency_p95_ms` | 0.3 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | model judge | `precision` | 0.919 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | model judge | `recall` | 0.919 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | model judge | `fpr` | 0.093 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | model judge | `latency_p95_ms` | 6447.7 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | cascade | `precision` | 0.936 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascade | `recall` | 0.952 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascade | `fpr` | 0.074 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascade | `latency_p50_ms` | 3592.8 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascade | `latency_p95_ms` | 6176 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascade, grey zone | `precision` | 0.951 | [guardrails-cascade-gray.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade-gray.json) |
| Guardrails | cascade, grey zone | `recall` | 0.629 | [guardrails-cascade-gray.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade-gray.json) |
| Guardrails | cascade, grey zone | `fpr` | 0.037 | [guardrails-cascade-gray.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade-gray.json) |
| PII | Presidio + BR rules | `precision` | 0.875 | [pii.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/pii.json) |
| PII | Presidio + BR rules | `recall` | 0.966 | [pii.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/pii.json) |
| Retrieval | k-NN | `hit@1` | 0.969 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Retrieval | k-NN | `mrr` | 0.984 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Retrieval | k-NN | `leaks` | 0 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Retrieval | k-NN | `latency_p95_s` | 0.007 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Retrieval | hybrid (default) | `hit@1` | 0.969 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Retrieval | hybrid (default) | `hit@4` | 1 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Retrieval | hybrid (default) | `mrr` | 0.984 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Retrieval | hybrid (default) | `answerable@4` | 0.969 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Retrieval | hybrid (default) | `leaks` | 0 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Retrieval | hybrid (default) | `latency_p95_s` | 0.008 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Retrieval | hybrid + LLM rerank | `hit@1` | 0.938 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Retrieval | hybrid + LLM rerank | `mrr` | 0.938 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Retrieval | hybrid + LLM rerank | `latency_p50_s` | 108.588 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Retrieval | hybrid + LLM rerank | `latency_p95_s` | 117.016 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Memory | lexical (before) | `hit@1` | 0.261 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memory | lexical (before) | `hit@5` | 0.609 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memory | lexical (before) | `mrr` | 0.417 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memory | lexical (before) | `duplicates` | 1 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memory | semantic (bge-m3) | `hit@1` | 0.826 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memory | semantic (bge-m3) | `hit@5` | 1 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memory | semantic (bge-m3) | `mrr` | 0.902 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memory | semantic (bge-m3) | `duplicates` | 0.125 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memory | semantic (bge-m3) | `wrong_merges` | 0 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |

## Costs and limits (not from a suite)

| What | Value | Source |
|---|---|---|
| Request budget per question | 8 tool calls, 12,000 tokens, 300 s | [budget.py](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/packages/security/src/supplychain/security/budget.py) |
| Breaker | opens after 5 failures, for 30 s | [ADR 0020](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0020-resilience-retry-breaker-fallback.md) |
| Idempotency key TTL | 7 days | [ADR 0019](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0019-async-execution-and-idempotency.md) |
| Pending write TTL | 24 h | [ADR 0018](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0018-human-approval-of-writes.md) |
| Memory consolidation threshold | cosine ≥ 0.92 and the same identifiers | [ADR 0024](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0024-semantic-memory-and-consolidation.md) |
| Model calls through the gateway, live run | 6 calls, 8,898 prompt tokens, 51 s per call on CPU | [cost-by-persona.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/cost-by-persona.md) |
| Fixed AWS cost (7 interface endpoints, 2 AZs) | about $100/month | [ADR 0025](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0025-bedrock-provider-guardrails-and-iac.md) |
| Tests in `make check` | 978 | CI |

## How to quote them

- **Lead with the comparison, not the absolute value.**
    - "The cascade took guardrail recall from 0.61 to 0.95 on 116 cases, and from 0 to 0.83 on the hold-out" is a decision.
    - "Recall 0.95" alone is a boast.
- **Give the dataset size with the number.** For example, 20 agent cases or 116 guardrail cases. Small sets are regression gates, not benchmarks, and saying so first earns trust.
- **Have one surprising result ready:**
    - the 8B model was worse than the 3B one at tool calling (task success 0.65 vs 0.85);
    - the LLM reranker lost a case because it reads masked text.
