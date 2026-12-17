# M10 · 12 — Semantic memory and consolidation, measured (backlog P08)

- **Date:** 2026-12-17
- **Commits:** see `git log --grep "P08"`
- **Lab challenge:** E (memory), continued

## Context
Long-term memory found facts by shared words and deduplicated only exact copies. P08 adds embeddings for recall and consolidation of near-duplicates, and an eval that compares the two versions. The decision is in [ADR 0024](../../adr/0024-semantic-memory-and-consolidation.md).

## What was built
- **Orchestrator:**
  - `Embedder` port, `cosine`, `identifiers` and `consolidates` (cosine ≥ 0.92 and the same identifiers);
  - `SqliteMemoryStore(embedder=…, embedder_name=…)`: a `record_vectors` table, recall by cosine, consolidation on save, backfill of missing vectors, fallback to words when the embedder fails, and vectors deleted with their records on erasure;
  - `OllamaEmbedder` (a copy of the kb-specialist one: services do not import each other);
  - setting `MEMORY_EMBEDDING_MODEL` (default `bge-m3`, empty for words only).
- **Evals:**
  - [memory.jsonl](../../evals/datasets/memory.jsonl): two profiles of facts, 23 later-session questions and 16 consolidation pairs;
  - suite `memory` on the real SQLite store; it runs lexical and semantic and writes [memory-compare.md](../../evals/reports/memory-compare.md);
  - a gate in `thresholds.yaml` with zero wrong merges.

## Results
| Metric | lexical | semantic |
|---|---|---|
| hit@1 | 0.261 | 0.826 |
| hit@5 | 0.609 | 1.0 |
| MRR | 0.417 | 0.902 |
| duplicates | 1.0 | 0.125 |
| wrong merges | 0 | 0 |

## What I learned
- **Measure the threshold before you trust it.** The planned 0.9 merged "S001 atrasa" with "S002 atrasa" (0.93). An embedding sees two sentences that differ in one code as the same sentence, and in supply chain the code is the whole fact. The identifier check is three lines and removes that class of error.
- **Price the two errors differently.** A duplicate wastes a prompt line; a wrong merge silently deletes knowledge. The threshold was set by the costly error (0.92), and one paraphrase is kept twice as the price.
- **Keep memory a convenience.** The embedder failing is a degraded recall, never a failed answer. The vectors are filled in later, so nothing has to be migrated.
- **Erasure has to follow the data into every derived form.** A vector of a sentence that mentions `<CPF_1>` is derived from personal data, so erasure deletes it too, in the same transaction.

## Interview angle
"How do you design long-term memory for an agent?"
- Separate short-term events from extracted long-term records.
- Retrieve by meaning, consolidate instead of appending, and decide which error is worse: a duplicate or a lost fact.
- Measure recall over sessions, and treat every derived artefact (summaries, vectors) as in scope for deletion.
