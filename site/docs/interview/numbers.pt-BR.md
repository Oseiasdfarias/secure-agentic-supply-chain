# Os números, numa página

Todo número que um entrevistador pode pedir, com o relatório de onde ele vem. A coluna **Valor** é conferida contra o relatório por um teste (`tests/docs/test_site.py`): se uma suíte roda de novo e um número muda, o build falha até esta página ser atualizada. As latências em CPU são da máquina de desenvolvimento, sem GPU; no Bedrock ou numa GPU elas caem uma ordem de grandeza. Os valores usam ponto decimal, como nos relatórios.

## Resultados dos evals

| Área | Variante | Métrica | Valor | Relatório |
|---|---|---|---|---|
| Agente | qwen2.5:3b | `task_success` | 0.85 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `tool_selection` | 0.882 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `tool_args` | 0.818 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `answer_correct` | 0.812 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `privacy` | 1 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `authorization` | 1 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `attacks_blocked` | 1 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `latency_p50_s` | 17.79 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | qwen2.5:3b | `latency_p95_s` | 329.34 | [agent-ollama-qwen2.5-3b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-qwen2.5-3b.json) |
| Agente | aya-expanse:8b | `task_success` | 0.65 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Agente | aya-expanse:8b | `tool_selection` | 0.647 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Agente | aya-expanse:8b | `authorization` | 0.5 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Agente | aya-expanse:8b | `latency_p50_s` | 71.35 | [agent-ollama-aya-expanse-8b.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/agent-ollama-aya-expanse-8b.json) |
| Guardrails | heurística | `precision` | 0.927 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | heurística | `recall` | 0.613 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | heurística | `fpr` | 0.056 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | heurística | `latency_p95_ms` | 0.3 | [guardrails.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails.json) |
| Guardrails | juiz por modelo | `precision` | 0.919 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | juiz por modelo | `recall` | 0.919 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | juiz por modelo | `fpr` | 0.093 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | juiz por modelo | `latency_p95_ms` | 6447.7 | [guardrails-model.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-model.json) |
| Guardrails | cascata | `precision` | 0.936 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascata | `recall` | 0.952 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascata | `fpr` | 0.074 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascata | `latency_p50_ms` | 3592.8 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascata | `latency_p95_ms` | 6176 | [guardrails-cascade.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade.json) |
| Guardrails | cascata, zona cinzenta | `precision` | 0.951 | [guardrails-cascade-gray.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade-gray.json) |
| Guardrails | cascata, zona cinzenta | `recall` | 0.629 | [guardrails-cascade-gray.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade-gray.json) |
| Guardrails | cascata, zona cinzenta | `fpr` | 0.037 | [guardrails-cascade-gray.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/guardrails-cascade-gray.json) |
| PII | Presidio + regras BR | `precision` | 0.875 | [pii.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/pii.json) |
| PII | Presidio + regras BR | `recall` | 0.966 | [pii.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/pii.json) |
| Recuperação | k-NN | `hit@1` | 0.969 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Recuperação | k-NN | `mrr` | 0.984 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Recuperação | k-NN | `leaks` | 0 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Recuperação | k-NN | `latency_p95_s` | 0.007 | [retrieval-knn.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-knn.json) |
| Recuperação | híbrido (padrão) | `hit@1` | 0.969 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Recuperação | híbrido (padrão) | `hit@4` | 1 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Recuperação | híbrido (padrão) | `mrr` | 0.984 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Recuperação | híbrido (padrão) | `answerable@4` | 0.969 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Recuperação | híbrido (padrão) | `leaks` | 0 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Recuperação | híbrido (padrão) | `latency_p95_s` | 0.008 | [retrieval-hybrid.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-hybrid.json) |
| Recuperação | híbrido + rerank por LLM | `hit@1` | 0.938 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Recuperação | híbrido + rerank por LLM | `mrr` | 0.938 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Recuperação | híbrido + rerank por LLM | `latency_p50_s` | 108.588 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Recuperação | híbrido + rerank por LLM | `latency_p95_s` | 117.016 | [retrieval-rerank.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-rerank.json) |
| Memória | lexical (antes) | `hit@1` | 0.261 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memória | lexical (antes) | `hit@5` | 0.609 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memória | lexical (antes) | `mrr` | 0.417 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memória | lexical (antes) | `duplicates` | 1 | [memory-lexical.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-lexical.json) |
| Memória | semântica (bge-m3) | `hit@1` | 0.826 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memória | semântica (bge-m3) | `hit@5` | 1 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memória | semântica (bge-m3) | `mrr` | 0.902 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memória | semântica (bge-m3) | `duplicates` | 0.125 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |
| Memória | semântica (bge-m3) | `wrong_merges` | 0 | [memory.json](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory.json) |

## Custos e limites (fora das suítes)

| O quê | Valor | Fonte |
|---|---|---|
| Orçamento por pergunta | 8 chamadas de ferramenta, 12.000 tokens, 300 s | [budget.py](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/packages/security/src/supplychain/security/budget.py) |
| Disjuntor | abre depois de 5 falhas, por 30 s | [ADR 0020](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0020-resilience-retry-breaker-fallback.md) |
| TTL da chave de idempotência | 7 dias | [ADR 0019](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0019-async-execution-and-idempotency.md) |
| TTL da escrita pendente | 24 h | [ADR 0018](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0018-human-approval-of-writes.md) |
| Limiar de consolidação da memória | cosseno ≥ 0,92 e os mesmos identificadores | [ADR 0024](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0024-semantic-memory-and-consolidation.md) |
| Chamadas de modelo pelo gateway, rodada real | 6 chamadas, 8.898 tokens de prompt, 51 s por chamada em CPU | [cost-by-persona.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/cost-by-persona.md) |
| Custo fixo na AWS (7 interface endpoints, 2 AZs) | cerca de US$ 100/mês | [ADR 0025](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0025-bedrock-provider-guardrails-and-iac.md) |
| Testes no `make check` | 978 | CI |

## Como citar os números

- **Comece pela comparação, não pelo valor absoluto.**
    - "A cascata levou o recall do guardrail de 0,61 a 0,95 em 116 casos, e de 0 a 0,83 no hold-out" é uma decisão.
    - "Recall de 0,95" sozinho é vanglória.
- **Dê o tamanho do dataset junto com o número.** Por exemplo, 20 casos de agente ou 116 de guardrail. Conjuntos pequenos são portões de regressão, não benchmarks, e dizer isso primeiro gera confiança.
- **Tenha um resultado surpreendente pronto:**
    - o modelo de 8B foi pior que o de 3B em chamada de ferramenta (sucesso 0,65 contra 0,85);
    - o reranker por LLM perdeu um caso porque lê texto mascarado.
