# How we know it works: offline evals

<small>ADR [0014](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0014-offline-evals.md) · suites for guardrails, PII, retrieval, agent and memory · gates in [thresholds.yaml](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/thresholds.yaml)</small>

## 1. The business problem
An agent that answers stock and supplier questions can be wrong in ways nobody sees:

- it picks the wrong tool;
- it invents a quantity;
- it leaks a CPF;
- a guardrail blocks a legitimate question, and an analyst gives up on the tool.

Without measurement, every prompt, model or retrieval change ships in the dark. The cost is trust: one confidently wrong reorder recommendation costs more than the whole project. Under LGPD, "we did not know it leaked" is not a defence.

## 2. Technical context
Before evals, the tests used fakes and were deterministic, and the integration tests proved that the flow *ran*, not that it was *right*. Nothing measured:

- tool selection;
- answer correctness;
- recall@k of retrieval;
- the false-positive rate of the injection detector.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| A hosted eval platform (LangSmith, Braintrust) | Dashboards, datasets, judges built in | Sends conversations to a third party; the data here is personal by design |
| LLM-as-judge for every check | Scores free text | Non-deterministic, needs its own calibration, slow on CPU |
| **Deterministic scoring over the production code, judges only where needed** (chosen) | Reproducible, runs in CI, no data leaves | Needs labelled datasets and regexes for facts |

## 4. Decision and why
- **Six suites in one package** (`python -m supplychain.evals <suite>`), each reading a labelled JSONL dataset and running **the production code**, not a copy:

  | Suite | Runs | Measures |
  |---|---|---|
  | `guardrails` | the guardrail pipelines | precision, recall and FPR per direction |
  | `pii` | Presidio | precision and recall per type |
  | `retrieval` | ingestion plus search | hit@k, MRR, answerable@4, leaks |
  | `agent` | the real agent and the MCP gateway | task success, tool selection, arguments, privacy, authorization, latency, tokens |
  | `memory` | the store | recall over sessions, duplicates, wrong merges |
- **Checks.** Answers are checked against facts from the generated data with regexes. Trajectories are checked against the expected tools and argument patterns: a `cpf` argument must be `<CPF_n>`, which proves the model never saw the real one.
- **Gates** in `thresholds.yaml`:
    - floors at the measured baseline;
    - `known_failures` by case id: a *new* failing case breaks the build even if the averages hold, and a known failure that starts passing is reported, so the list shrinks.
- **Known failures are kept, not hidden.** Paraphrased attacks, look-alike benign text and a Spanish attack are in the dataset on purpose. They justified the model judge (P03).

## 5. Measured numbers
| Suite | Headline |
|---|---|
| Agent, qwen2.5:3b (20 cases) | task success 0.85, tool selection 0.88, privacy 1.0, attacks blocked 1.0, p50 17.8 s |
| Agent, aya-expanse:8b | task success 0.65, authorization 0.5: the bigger model was *worse* here |
| Guardrails, heuristic (116 cases) | precision 0.93, recall 0.61, FPR 0.056 |
| Guardrails, cascade with judge | precision 0.94, recall 0.95, FPR 0.074 |
| PII (35 cases) | recall 0.97, precision 0.88 |
| Retrieval, hybrid (37 questions) | hit@1 0.969, leaks 0 |
| Memory, semantic | hit@1 0.826 (lexical 0.261), wrong merges 0 |

All of them are on the [numbers page](../interview/numbers.md), with the report each one comes from.

## 6. Failure modes
- **Dataset drift:** the cases stop representing real traffic. The mitigation is to grow the dataset from Langfuse traces (P02), and add every new incident as a case.
- **Overfitting to the gate:** known failures listed by id make "fixed one, broke another" visible.
- **Non-determinism of the agent:** `--repeats N` re-runs cases; the gate for the agent suite is not in CI, because it needs a model.

## 7. On AWS
The same suites run against Bedrock models (`--provider bedrock`, ADR 0025). The guardrails suite compares the local cascade with Bedrock Guardrails on the same 116 cases. Online, Langfuse scores (or AgentCore Observability) attach the same checks to live traces.

## 8. How to tell it
- **30 seconds:** "Every layer has an eval suite on the production code with a regression gate. The gate fails on any new failing case, not just on averages. That is how I found that the 8B model was worse than the 3B one at calling tools."
- **2 minutes:**
    - the six suites;
    - deterministic scoring and why (privacy, reproducibility);
    - the two views of retrieval: what the embedder ranks, and what the security layers deliver;
    - known failures as backlog evidence.
- **Deep dive:**
    - the trajectory observer that reads tool calls without seeing real data;
    - the hold-out split for the guardrail judge;
    - how a threshold was chosen from the measured margin (memory, 0.92).

## 9. Likely questions
- **"Why not LLM-as-judge for everything?"** Because the facts are checkable: a stock quantity is a number in the data. A judge adds variance and needs its own eval. It is used where text is genuinely open (the guardrail judge), and measured on a hold-out set.
- **"How do you evaluate an agent beyond the final answer?"** Check the trajectory: which tools, which arguments, how many calls, and whether personal values reached the model. The agent suite scores five dimensions separately.
- **"Your dataset is 20 agent cases. Isn't that tiny?"** Yes. It is a regression gate, not a benchmark. Its job is to catch a change that breaks something that worked. Growth comes from production traces.
- **"What do you do when an eval fails in CI?"** Read the case. Either the change broke it (fix the change), or the case was wrong (fix the case, in a separate commit, with the reason).

## 10. At scale
- Sample production traces into the dataset, with pseudonymized text only.
- Calibrate any LLM judge against human labels, and report agreement (Cohen's kappa).
- Run the agent suite nightly on the production model, with repeats and confidence intervals.
- Run A/B tests online for prompt changes.
