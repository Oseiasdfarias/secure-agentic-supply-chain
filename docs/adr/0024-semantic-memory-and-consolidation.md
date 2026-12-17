# ADR 0024 — Semantic long-term memory: embeddings for recall, consolidation guarded by identifiers

- **Status:** accepted · 2026-12-17 · backlog P08

## Context
- **Ranking.** Long-term memory records (ADR 0008) were ranked by word overlap with the question, newest first on ties ([sqlite_memory.py](../../services/orchestrator/src/supplychain/orchestrator/adapters/sqlite_memory.py)). A question with no word in common with the fact that answers it found it only by luck, like "qual parceiro demora?" for "o fornecedor S001 atrasa".
- **Duplicates.** Deduplication was exact. Each extraction that rephrased a known fact added another copy, and the copies then competed for the five slots the prompt has.
- **The target.** AgentCore Memory does both: semantic retrieval, and consolidation of a new memory into an existing one.

## Options
1. **Vectors in a vector database** (OpenSearch, already running for the knowledge base). This brings a network dependency and a second copy of personal-ish data into a store that the erasure flow (ADR 0012) does not cover.
2. **Vectors in the SQLite file, with cosine computed in Python** (chosen).
   - A namespace holds hundreds of records, not millions.
   - Erasure stays one transaction on one file.
3. **Consolidation by cosine alone**, at the planned 0.9. Measured before coding, it is wrong: bge-m3 scores "fornecedor S001 atrasa às sextas" against "fornecedor S002 atrasa às sextas" at **0.93**, and SKU-0013 against SKU-0014 at 0.93. A cosine rule merges two suppliers into one and loses a fact.
4. **Consolidation by cosine plus the same identifiers** (chosen). Identifiers are:
   - words with a digit (codes, SKUs, pseudonym tokens, years);
   - capitalised names past the start of a sentence.
5. **Consolidation by an LLM** ("are these the same fact?"). It is the most accurate, but it adds one model call per stored fact, and the model reads text that a user influenced. Rejected for now; it is the next step if the dataset grows past what the rule handles.

## Decision
- **Port:** `Embedder.embed(texts)` in [memory.py](../../services/orchestrator/src/supplychain/orchestrator/application/memory.py). The rule `consolidates(similarity, new, old)` is domain code there too.
- **Storage:** vectors live in a `record_vectors` table, one float32 BLOB per record, tagged with the model that made it. A vector from another model counts as missing and is re-embedded.
- **Recall:** ranks a namespace by cosine to the question. An empty question means newest first, with no embedding call.
- **Consolidation:** a new fact whose most similar stored fact reaches cosine **≥ 0.92**, with the same identifiers, **updates** that record (content, strategy and date). Otherwise it is inserted. This also works inside one batch.
- **Degradation:** if the embedder fails, memory works as before P08 (word overlap, exact dedup), and the missing vectors are filled at the next recall. A store created before P08 is backfilled the same way.
- **Erasure:** `purge_token` deletes the vector rows of every record it deletes, in the same transaction.
- **Configuration:** `MEMORY_EMBEDDING_MODEL=bge-m3` (empty: lexical). The embedder is always the local Ollama, because memory holds pseudonymized conversation data.

## Measurements
`make eval SUITE=memory`: 23 recall questions over two profiles (22 facts) and 16 consolidation pairs (8 paraphrases, 8 near-misses about different things). Report: [memory-compare.md](../../evals/reports/memory-compare.md).

| Metric | lexical (before) | semantic (bge-m3) |
|---|---|---|
| hit@1 | 0.261 | 0.826 |
| hit@5 (what the prompt gets) | 0.609 | 1.0 |
| MRR | 0.417 | 0.902 |
| duplicates (paraphrase kept twice) | 1.0 | 0.125 |
| wrong merges (a fact lost) | 0 | 0 |
| consolidation accuracy | 0.5 | 0.938 |

**The threshold was measured, not assumed.**
- Paraphrases scored from 0.889 to 0.983. Different facts with different identifiers reached 0.932, and the identifier check stops those.
- Different facts with the *same* identifiers reached 0.901: "S003 teve problemas de qualidade" vs "S003 teve atraso". At 0.9 that pair merged, which is one wrong merge.
- The errors cost different amounts. A wrong merge loses a fact; a duplicate costs one line of prompt. So the threshold went up to **0.92**, the lowest value with no wrong merge, and one paraphrase (0.889) is now kept twice.
- The margin is thin (0.901 against 0.925), and the set of pairs is small: the gate's ceiling on wrong merges is zero.

## Consequences
- The gate is in [thresholds.yaml](../../evals/thresholds.yaml). It needs Ollama, so it runs with `make eval SUITE=memory` and is not part of `eval-check`. The four recall misses and the kept paraphrase are listed as known failures.
- **Contradictions are not resolved.** "Prefere tabelas" and "prefere gráficos" score 0.87: both stay, and the agent sees both. An update of a preference needs either an LLM merge step or a "supersedes" rule. Left open.
- Each recall embeds the question once per namespace (three per question, about 0.1 s each on CPU). That is acceptable locally; a cache per request is the obvious next step.
- **On AgentCore**, the managed semantic strategy replaces the store and its consolidation. The eval stays: it scores any `MemoryStore`.
