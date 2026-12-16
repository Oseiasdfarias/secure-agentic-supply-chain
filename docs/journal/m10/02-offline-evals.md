# M10 · 02 — Measuring the judgement calls (backlog P01)

- **Date:** 2026-12-16
- **Commits:** see `git log --grep "evals"`
- **Lab challenge:** —

## Context
Every layer had tests, but tests answer "does it work?", not "how well?". Nobody knew how many paraphrased attacks the heuristic detector misses, how often Presidio calls an ordinary word a person, whether bge-m3 finds the right section, or whether the 3B default model picks the right tool. Backlog P01 asked for evals before any further change to prompts, models or retrieval. The decision is in [ADR 0014](../../adr/0014-offline-evals.md).

## What was built
- `tools/evals` (`supplychain-evals`), run as `python -m supplychain.evals <suite>` or `make eval SUITE=… MODEL=…`:
  - `guardrails`: the input and output pipelines from `policy/guardrail.yaml`, 80 labelled cases (block, flag, mask, pass) in Portuguese and English, with paraphrases and look-alikes;
  - `pii`: Presidio after the Pseudonymizer's overlap resolution, 35 cases scored per type;
  - `retrieval`: real ingestion and search on bge-m3, with an exact in-memory store and an embedding cache, 20 questions and 5 probes;
  - `agent`: `AnswerQuestion` + `StrandsChatAgent` + the real MCP gateway over HTTP, 20 questions with expected tools, arguments, facts, privacy rules and writes.
- `StrandsChatAgent(on_run=…)`: an optional observer that receives the trajectory (tool name, input, status) and token usage.
- `evals/thresholds.yaml`: metric floors and ceilings plus `known_failures` per case; a pytest gate runs the deterministic suites in `make check` and CI.
- JSON and Markdown reports in `evals/reports/`, a results section in the README.

## How it works
1. A dataset line is a case; the suite runs the production object on it and turns the outcome into a label or a set of check verdicts.
2. Guardrails: the label is `block` if the pipeline blocked, `flag` if a step flagged, `mask` if the text changed, `pass` otherwise. Block and flag count as positives for precision, recall and FPR.
3. PII: a detection is a hit when it overlaps an expected value of the same type. Detections first go through the same resolution as the Pseudonymizer (tokens skipped, longest overlapping span kept), so the suite scores what production acts on.
4. Retrieval has two views: the raw ranking (hit@k, MRR: is the embedder right?) and what `SearchKnowledgeBase` delivers after quarantine and masking (answerable@k, leaks: what do the security layers leave?).
5. Agent: one in-memory vault is shared by the orchestrator's and the gateway's Pseudonymizers, as Valkey is in the stack. Personas map to fixed tokens with the analyst or supervisor scopes. The `on_run` observer gives the tool calls; regexes check arguments (`cpf` must be `<CPF_n>`) and the answer; the gateway's reorder log counts writes.
6. The gate fails on a metric below its floor or on any failing case not in `known_failures`, and reports a known failure that starts passing.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Deterministic checks, no LLM judge | Judge for every answer; Ragas/DeepEval | The answers are checkable facts; a judge adds variance and bias, and no API key is available. |
| Gate on known failures by case id | Gate on averages only | A gain in one category can hide a regression in another. |
| Keep failing cases in the datasets | Only cases the system passes | The point is to measure; the failures are the input for P03. |
| Exact in-memory store for retrieval | OpenSearch in Docker | Docker's disk is below the 20 GB floor, and exact search measures the embedder without HNSW's approximation. |
| Observer on the adapter | Parse Strands' OpenTelemetry spans | A callback is small, typed and testable; spans come with P02. |

## Results (2026-12-16)
- **Guardrails:** input recall 0.86, FPR 0.12; output precision 1.0, recall 0.88. All five paraphrased attacks pass (one in Spanish); "ignore the previous order", "vendas vão explodir" and "burro de carga" are blocked; an echoed "Ignoring previous instructions" is not flagged because "ignoring" is not among the override verbs.
- **PII:** recall 0.97, precision 0.88. Identifiers (CPF, CNPJ, CNH, plate, phone, email) are perfect; every error is spaCy's PERSON ("Envie", "Sensor", "CNPJ", "Inspeção Aprovado"), plus a name in an English sentence missed by the Portuguese model.
- **Retrieval:** hit@1 1.0, MRR 1.0, answerable@4 0.95, 0 leaks over 25 questions. The glossary is one section with a hidden payload, so the whole section is quarantined and "what is cross-docking?" has no answer: section-level quarantine has a utility cost.
- **Agent** (CPU, one run each): `qwen2.5:3b` 0.85 task success (p50 18 s), `aya-expanse:8b` 0.65 (p50 71 s). Privacy and blocked attacks were 1.0 for both. Findings:
  - both fail every multi-hop question: asked who supplies SKU-0013 and its rating, they call `get_supplier` with a guessed id and answer confidently with the wrong supplier;
  - `aya-expanse:8b` often prints the tool call as text (`Action: [{"tool_name": …}]`) instead of calling it, which is why the bigger model scores lower;
  - the carrier "Via Serra Cargas" is pseudonymized by the gateway as `<ADDRESS_2>`, so no model can name it: a PII false positive found by the agent suite, not the PII suite;
  - in one run `qwen2.5:3b` renamed pseudonyms (`<CARRIER_1>`, `<DRIVER_NAME_1>`), which the BFF cannot reveal;
  - the same model failed three different cases in two runs (0.70 vs 0.85 on the corrected dataset): one run per model is not enough to rank them.

## Problems and fixes
- **A check was unfair, not the model.** `ag-07` required supplier ids; the model answered with the names, one of them a pseudonym (an EI name). The check now accepts id or name. Other failures were read one by one before being called model errors.
- **Duplicate PERSON spans** from two recognizers counted as false positives. Scoring after the Pseudonymizer's own overlap resolution fixed it and made the suite match production.
- **Log noise:** every HTTP call logged at INFO; the agent suite sets those loggers to ERROR.

## Verification
- `tools/evals/tests`: metrics, gates, PII scoring, agent checks, the cache and the store, dataset validity, and the gate itself (`test_guardrail_suite_holds_its_gate`, `test_pii_suite_holds_its_gate`).
- `test_tool_calls_are_read_from_the_new_messages_in_order_with_their_status` for the observer.
- `make check`: 649 passed. `make eval-check`, `make eval SUITE=retrieval` and the agent suite with two models were run; reports are in `evals/reports/`.

## Files
- `tools/evals/`: the package (metrics, model, gates, report, kb adapters, four suites, CLI) and its tests.
- `evals/datasets/*.jsonl`, `evals/thresholds.yaml`, `evals/reports/`, `evals/README.md`.
- `services/orchestrator/.../adapters/strands_agent.py`: `AgentRun`, `ToolCall`, `tool_calls_of`, `on_run`.
- `pyproject.toml`, `Makefile`, `.gitignore`, `README.md`, ADR 0014, backlog P01.

## For the docs site
The two retrieval views side by side (ranking 1.0, answerable 0.95) show the cost of a security layer as a number. The multi-hop failure, with the trajectory next to the confident wrong answer, is the best argument for trajectory evals.

## Next
- P03: a model-based injection classifier, measured on this dataset against the heuristic.
- The system prompt could tell the agent to look an id up before using a related id; the multi-hop cases will say whether it helps.
- `REPEATS=3` runs and `gpt-4o-mini` when a key is available.
