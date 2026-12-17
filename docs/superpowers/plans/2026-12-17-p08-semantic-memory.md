# P08 Semantic Memory Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Long-term memory records get bge-m3 embeddings; recall ranks by cosine and consolidation updates a
near-duplicate fact instead of storing it twice. Erasure by pseudonym removes the vectors too.

**Architecture:** An `Embedder` port in `application/memory.py`; the consolidation rule (`consolidates`) is
domain code there too. `SqliteMemoryStore` takes an optional embedder: vectors live in a `record_vectors`
table (float32 BLOB, tagged with the model name), cosine is computed in Python (hundreds of records).
Without an embedder, or when it fails, the store behaves exactly as before (lexical ranking, exact dedup).

**Tech Stack:** Python 3.13, SQLite, Ollama bge-m3, the evals harness.

**Spec:** master plan `2026-12-16-backlog-local-e-site-de-estudo.md`, Fase 10; backlog P08.

## Global Constraints

- Consolidation threshold: cosine ≥ 0.9 (master plan).
- **Measured before coding:** bge-m3 gives 0.93 to "fornecedor S001 atrasa…" vs "fornecedor S002 atrasa…"
  and 0.93 to SKU-0013 vs SKU-0014. So consolidation also requires the same identifiers (words with a
  digit, pseudonym tokens, capitalised names past the sentence start). Ruling recorded in the ledger.
- Erasure (ADR 0012): `purge_token` deletes the vector rows of every record it deletes.
- Memory is a convenience: an embedder failure degrades to lexical, never fails the answer.
- Vectors are stored with their model name; a vector from another model is treated as missing.

## Review Focus

1. Embedder down at save time → record stored without a vector, re-embedded at the next recall.
2. Empty query → newest first, no embedding call.
3. Two records in one batch that consolidate with each other.
4. An existing DB from before P08 (no `record_vectors` rows) → backfilled at recall.
5. Consolidation that would update content to a value equal to another row (UNIQUE constraint).

## Tasks

### Task 1: domain rule and port (`application/memory.py`)
- `class Embedder(Protocol): def embed(self, texts: Sequence[str]) -> list[list[float]]`
- `SIMILAR = 0.9`; `identifiers(text) -> frozenset[str]`; `cosine(a, b) -> float`;
  `consolidates(similarity: float, new: str, old: str) -> bool`.
- Tests `tests/unit/test_semantic_memory.py`: paraphrase with same id consolidates; S001 vs S002 does not;
  below threshold does not; pseudonym tokens count as identifiers.

### Task 2: store (`adapters/sqlite_memory.py`)
- `SqliteMemoryStore(..., embedder: Embedder | None = None, embedder_name: str = "")`.
- Tests in `tests/adapters/test_sqlite_memory.py` with a fake embedder: semantic ranking beats lexical;
  consolidation updates content and keeps one row; distinct ids keep two rows; purge removes the vector;
  embedder failure → lexical + backfill; empty query does not embed; model change re-embeds.

### Task 3: wiring
- `adapters/ollama_embedder.py` (orchestrator copy of the kb adapter: services do not import each other).
- Settings `memory_embedding_model: str = "bge-m3"` ("" = lexical); `make_memory` passes it.
- `.env.example` line.

### Task 4: eval suite `memory`
- `evals/datasets/memory.jsonl`: profiles (facts), recall questions, consolidation pairs.
- `tools/evals/.../suites/memory.py`: `run(dataset, store_factory, name) -> SuiteResult`, metrics
  `hit@1`, `mrr`, `duplicates`, `wrong_merges`, `consolidation_accuracy`.
- CLI suite `memory` runs lexical and semantic, writes `memory-lexical`, `memory` (gated) and
  `memory-compare.md`. Thresholds at the measured baseline, `wrong_merges` max 0.
- Offline test of the suite with a fake embedder.

### Task 5: docs and gate
- ADR 0024, journal M10·12, backlog P08 Feita, journal README, README ADR list.
- Gate: make check, eval-check, `make eval SUITE=memory` with `--check`, mkdocs strict, integration subset.
