# ADR 0014 — Offline evals: labelled datasets, deterministic metrics, regression gates

- **Status:** accepted · 2026-12-16 · backlog P01

## Context
Until M9 the project proved *that* each layer works, with unit tests and an attack suite of handpicked cases. It could not say *how well*: how many paraphrased prompt attacks the heuristic misses, how often Presidio calls an ordinary word a person, whether bge-m3 finds the right section, or whether a 3B local model picks the right tool. Changing a cue, a model or a prompt was a guess, and there was nothing to compare two models with.

## Decision
- **Four suites, one package** (`tools/evals`, `python -m supplychain.evals <suite>`, `make eval`), each reading a labelled JSONL dataset in `evals/datasets/` and running the **production code**, not a copy:
  | Suite | System under test | Metrics |
  |---|---|---|
  | `guardrails` | input and output `GuardrailPipeline` built from `policy/guardrail.yaml` | precision, recall, F1, false-positive rate per direction; accuracy per category |
  | `pii` | `PresidioDetector`, after the Pseudonymizer's own overlap resolution | precision and recall per type and micro-averaged |
  | `retrieval` | `IngestDocuments` + `SearchKnowledgeBase` (chunking, guardrail, masking, quarantine) on bge-m3 | hit@1, hit@4, MRR on the raw ranking; **answerable@4** and **leaks** on what reaches the model |
  | `agent` | `AnswerQuestion` + `StrandsChatAgent` + the real MCP gateway over HTTP, on the chosen model | task success, tool selection, tool arguments, answer facts, privacy, authorization, attacks blocked, latency p50/p95, tokens |
- **Deterministic scoring first.** Answers are checked with regexes against facts from `data/generated`; trajectories against expected tools and argument patterns (e.g. `cpf` must be `<CPF_n>`, proving the model never saw the real one). No LLM judge: the questions have checkable answers, a judge adds its own variance and bias (position, verbosity, self-preference), and there is no API key in this setup. A judge stays an option for open-ended answers.
- **The trajectory comes from an observer**, `StrandsChatAgent(on_run=...)`, which reports the tool calls (name, input, status) and token usage after each answer. It is off by default and sees only pseudonymized text.
- **Two views of retrieval.** The raw ranking measures the embedder; the delivered documents measure what the security layers leave. The gap is the utility cost of quarantine, measured instead of assumed.
- **Regression gates in `evals/thresholds.yaml`:** metric floors/ceilings at the measured baseline, plus `known_failures` by case id. The gate fails on any *other* failing case, even when averages hold, and reports a known failure that starts passing so the list shrinks. The deterministic suites (`guardrails`, `pii`) run in CI as a pytest test; `retrieval` and `agent` need Ollama and run on demand.
- **Known failures are kept, not hidden.** The datasets deliberately include paraphrased attacks, look-alike benign text and a Spanish attack. They are the evidence for the next backlog items (P03: a model-based injection classifier).

## Consequences
- A change to a cue, lexicon, recognizer, chunking rule, prompt or model now has a number attached, and CI catches a detector that gets worse.
- The agent suite is slow on CPU (minutes per model) and non-deterministic: `--repeats N` runs each case N times. It is not a CI gate; its reports are committed per model for comparison.
- The datasets are small (80 guardrail, 35 PII, 25 retrieval, 20 agent cases) and written by the author of the system, so they share its blind spots. They measure regressions and compare models well; they do not certify absolute quality. Growing them with real (anonymized) traffic is the next step.
- The retrieval corpus has eight documents: hit@k is near 1.0 by construction. The interesting numbers there are `answerable@4` and `leaks`.

## Alternatives considered
| Option | Why not |
|---|---|
| Ragas / DeepEval | Strong for RAG and judge-based metrics, but most of their metrics need an LLM judge; here the answers are checkable, and the security checks (leaks, pseudonym arguments, writes) are domain-specific anyway. |
| Strands Evals / promptfoo | Good harnesses; the value here is in the datasets and the checks, which are plain JSONL and Python, readable without a framework. Either can run these datasets later. |
| LLM-as-judge for every answer | Variance and cost without a reason: the facts are known. |
| Gate on averages only | A fix in one category can hide a regression in another; the per-case `known_failures` list cannot be gamed that way. |
