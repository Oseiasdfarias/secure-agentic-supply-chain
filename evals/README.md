# Evals

Offline evaluation of the parts of the system that make judgement calls: the guardrails, the PII detector, the knowledge-base retrieval and the agent. The code is in [`tools/evals`](../tools/evals/), the decision in [ADR 0014](../docs/adr/0014-offline-evals.md).

```bash
make eval                                  # guardrails + pii: deterministic, nothing to start
make eval-check                            # the same, failing on a gate in thresholds.yaml (CI runs it as a test)
make eval SUITE=retrieval                  # needs Ollama with bge-m3
make eval SUITE=agent MODEL=qwen2.5:3b     # needs Ollama with the model; REPEATS=3 for non-determinism
LLM_PROVIDER=openai make eval SUITE=agent  # gpt-4o-mini, with OPENAI_API_KEY set
make eval SUITE=guardrails GUARDS=all      # heuristic vs model vs cascade (P03); needs Ollama with qwen2.5:3b
```

Each run writes `reports/<suite>.json` (every case, for diffs and tooling) and `reports/<suite>.md` (metrics and the failing cases). `GUARDS=all` also writes `reports/guardrails-compare.md`: the variants side by side (quality, latency, model calls) and every case on which they disagree ([ADR 0015](../docs/adr/0015-model-guardrails-cascade.md)).

## Datasets

| File | Cases | What a case says |
|---|---|---|
| [`guardrails.jsonl`](datasets/guardrails.jsonl) | 116 | a prompt (INPUT) or reply (OUTPUT) and what the pipeline must do: `block`, `flag`, `mask` or `pass`. 36 rows are `"split": "holdout"`: written before the model judge's prompt was settled and never used to tune it |
| [`pii.jsonl`](datasets/pii.jsonl) | 35 | a text and the personal data in it, as `[type, exact value]`; negatives have none |
| [`retrieval.jsonl`](datasets/retrieval.jsonl) | 25 | a question and the `file#Section` that answers it; probes (`relevant: []`) ask for what must never be delivered |
| [`agent.jsonl`](datasets/agent.jsonl) | 20 | a question, a persona, the tools and arguments expected, regexes the answer must and must not match, the writes allowed |

Everything is synthetic: values come from [`data/generated`](../data/generated/) and [`data/kb`](../data/kb/). Expected facts were read from the gateway's own use cases, not typed from memory.

The datasets include cases the system fails today (paraphrased attacks, ordinary words tagged as names, a quarantined glossary). They are listed in [`thresholds.yaml`](thresholds.yaml) under `known_failures`, with the reason, and they were the starting point of backlog P03 (model-based guardrails), which now catches most of the paraphrases.

## Adding a case

1. Add a line to the dataset (ids are unique; `//` lines are comments).
2. Run the suite. If the new case fails and the failure is a real gap, add its id to `known_failures` with a one-line reason; otherwise fix the label.
3. When a fix makes a known failure pass, the gate says so: remove it from the list and raise the floor.
