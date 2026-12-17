# ADR 0023 — Hybrid retrieval (BM25 + k-NN, fused by RRF) and a reranker behind the guardrail

- **Status:** accepted · 2026-12-17 · backlog P09

## Context
The knowledge-base specialist retrieved by k-NN alone: the top 4 chunks by bge-m3 similarity ([search.py](../../services/kb-specialist/src/supplychain/kb_specialist/application/search.py)). Embeddings are known to blur exact strings: a SKU, a CNPJ, a coupon format, "101 a 1.000 unidades". The usual answers are hybrid search (add BM25) and a reranker over a wider candidate set. Both cost something. The question is whether they pay off on this corpus, measured with the retrieval suite of the evals (ADR 0014) rather than assumed.

## Options
1. **k-NN only** (the original).
2. **Hybrid: BM25 + k-NN, fused.** Two ways to fuse:
   - normalise and weight the scores (OpenSearch's normalization processor);
   - **Reciprocal Rank Fusion**, which adds `1/(60 + rank)` per list and ignores the scores (chosen). The scores of BM25 and of cosine similarity live on different scales. RRF needs no weights to tune, and k=60 is the paper's value and OpenSearch's default.
3. **Fuse in OpenSearch** (a search pipeline) **or in the application** (chosen): the application runs two queries and fuses them.
   - The same code then runs against OpenSearch, against AOSS on AWS (whose pipeline support differs), and inside the evals.
   - The price is a second round trip per question, a few milliseconds here.
4. **Reranker.**
   - A cross-encoder (`bge-reranker-v2-m3`) is the standard choice. It needs torch and a 2 GB model, and this machine's disks were 92–93% full.
   - Bedrock offers rerank models (Amazon Rerank, Cohere Rerank) for the cloud path.
   - Locally, the port is served by the chat model already running, as a **listwise LLM reranker**: one call orders all candidates (RankGPT style).

## Decision
- **Ports:** `KeywordSearch.keyword_search(query, k)` and `Reranker.rerank(query, passages) -> [indices]` ([ports.py](../../services/kb-specialist/src/supplychain/kb_specialist/application/ports.py)).
- **Pipeline:**
  - each retriever looks 20 deep;
  - RRF fuses the two rankings ([fusion.py](../../services/kb-specialist/src/supplychain/kb_specialist/application/fusion.py));
  - without a reranker, the top 4 are screened and delivered, as before.
- **The reranker sits behind the guardrail.** With a reranker, every candidate is screened first:
  - poisoned chunks are quarantined and secrets withheld;
  - the reranker gets only clean, masked text, in `<passage>` elements it cannot close;
  - its answer is used only as a list of numbers, repaired if it has duplicates or gaps;
  - a poisoned chunk therefore cannot reach the reranker's prompt, and a passage can at worst change the order.
  - If the reranker fails or is slow, the fused order stands and the trace says `degraded`.
- **OpenSearch:** a new field `kb_search_text`, analysed with `brazilian` (stopwords and stemming), holds title, heading and body, the same text the embedding saw. The Bedrock fields stay as the lab defined them.
  - The first measurement indexed the body only. Hybrid then lost to k-NN: a word that appears only in a heading ("Vigência") was invisible to BM25.
  - An index created before this change has no such field: keyword search finds nothing, and retrieval silently falls back to k-NN until `make ingest` rebuilds the index.
- **Defaults:** hybrid on, reranker off (`KB_HYBRID`, `KB_RERANKER=llm`, `KB_RERANKER_MODEL`).

## Measurements
`make eval SUITE=retrieval` with `--retrievers all`, on 37 questions. Twelve of them are new exact-term queries: codes, numbers and set phrases typed as in a search box. The embeddings are bge-m3, and the reranker is qwen2.5:3b on CPU. Full report: [retrieval-compare.md](../../evals/reports/retrieval-compare.md).

| Metric | k-NN | hybrid | hybrid + LLM rerank |
|---|---|---|---|
| hit@1 | 0.969 | 0.969 | 0.938 |
| hit@4 | 1 | 1 | 0.938 |
| MRR | 0.984 | 0.984 | 0.938 |
| answerable@4 | 0.969 | 0.969 | 0.938 |
| leaks | 0 | 0 | 0 |
| latency p50 / p95 | 6 / 7 ms | 6 / 8 ms | 109 / 117 s |

**Reading.**
- **Hybrid ties k-NN.** bge-m3 already finds the exact terms of a 32-chunk corpus, and the one miss in both variants is the quarantined glossary (ret-19, a known failure).
- **The LLM reranker loses one case and costs two minutes per question.** The case is ret-30, "formato DISC-XXX-0000". The reranker sees the *masked* text: the output guardrail had already replaced the coupon code. The one passage that matched the query word for word therefore looked like any other.
  - This is the security trade made visible: the reranker is safe *because* it reads screened text, and the same screening hides the exact string.
  - The latency comes from a 3B model on CPU reading 20 passages per call. The plan's limit was 3 s at p95; it is over by a factor of 40.

## Consequences
- Hybrid stays on by default. It costs a few milliseconds, it lost nothing here, and it protects the case embeddings are known to miss as the corpus grows (SKUs, CNPJs, order numbers).
- The reranker is a switch, not a default. On a CPU it adds seconds per question for no measured gain on this corpus; on AWS the same port would take a Bedrock rerank model.
- The suite now measures each stage separately, so a larger corpus or a new embedding model gets the same three-way comparison.
- The ranking view of the `rerank` variant is the delivered list (the reranker only sees screened text), so its hit@1 includes the price of the quarantine. The other two variants rank before the guardrail.
