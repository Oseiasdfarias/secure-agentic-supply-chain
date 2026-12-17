# M10 · 11 — Hybrid retrieval and a reranker, measured (backlog P09)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P09"`
- **Lab challenge:** —

## Context
The knowledge base retrieved by k-NN only. Hybrid search and reranking are the standard fixes for what embeddings miss: codes, names and numbers. P09 built both and measured each stage on the retrieval suite, instead of assuming a gain. The decision is in [ADR 0023](../../adr/0023-hybrid-retrieval-rrf-and-reranker.md).

## What was built
- **kb-specialist:**
  - `fusion.reciprocal_rank_fusion` (k=60);
  - `SearchKnowledgeBase(keywords=…, reranker=…)`: 20 candidates per retriever, fused. With a reranker, every candidate is screened before the reranker sees it, and a failed or slow reranker falls back to the fused order (`degraded` in the trace);
  - `OpenSearchVectorStore.keyword_search` searches a new `kb_search_text` field (title, heading and body, `brazilian` analyzer);
  - `OllamaListwiseReranker` makes one call that returns `{"ranking": [...]}`. Passages are cut to 600 characters and sit in elements they cannot close;
  - settings `KB_HYBRID` (on), `KB_RERANKER` (`llm` or off) and `KB_RERANKER_MODEL`.
- **Evals:**
  - an in-memory BM25 (k1=1.2, b=0.75, Portuguese stopwords) next to the exact k-NN store;
  - the retrieval suite takes a retriever (`knn`, `hybrid`, `rerank`) and reports p50/p95 latency;
  - `--retrievers all` writes [retrieval-compare.md](../../evals/reports/retrieval-compare.md);
  - 12 new exact-term questions.

## Results
| Metric | k-NN | hybrid | hybrid + LLM rerank |
|---|---|---|---|
| hit@1 | 0.969 | 0.969 | 0.938 |
| hit@4 | 1 | 1 | 0.938 |
| MRR | 0.984 | 0.984 | 0.938 |
| answerable@4 | 0.969 | 0.969 | 0.938 |
| leaks | 0 | 0 | 0 |
| latency p50 / p95 | 6 / 7 ms | 6 / 8 ms | 109 / 117 s |

- Hybrid ties k-NN: on 32 clean chunks, bge-m3 finds even "101 a 1.000 unidades" and "CNPJ ativo".
- The LLM reranker loses ret-30 ("formato DISC-XXX-0000"). The code it should match is masked by the guardrail before the reranker reads it. It also takes about 110 s per question on CPU, so it stays off by default.
- No variant leaks: the quarantine holds whatever retrieves the chunks.

## What I learned
- The first hybrid run was *worse* than k-NN. BM25 indexed only the body, while the embedding had seen title, heading and body. A question about "vigência" matched the heading only through the vector. Parity between what each retriever sees matters more than the fusion formula.
- On a small, clean corpus with a strong multilingual embedder (bge-m3), exact terms are already found. The value of hybrid shows at scale, with SKUs and identifiers. The honest report is "no gain here, no loss, kept for the cases we know embeddings miss".
- Masking before the reranker has a price: the reranker cannot match a string it never sees. Security and ranking quality pulled in opposite directions on exactly one case, and the eval showed which one.
- The reranker is a model reading untrusted text. Putting it after the guardrail, and using only numbers from its answer, keeps it from becoming a new injection point.

## Interview angle
"How would you improve RAG quality?"
- Measure first: hit@k, MRR and answerable@k, per stage.
- Add BM25 with RRF, with no score weights to tune.
- Rerank a wider candidate set.
- Check every stage's latency against its gain.
- Keep the retrieval stages behind the same security screen as the generation.
