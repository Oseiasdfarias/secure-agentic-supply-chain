# Models: a gateway with aliases, routing by data classification, providers behind one factory

<small>ADRs [0021](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0021-model-gateway-litellm-and-routing.md), [0025](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0025-bedrock-provider-guardrails-and-iac.md) · config [litellm/config.yaml](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/config/litellm/config.yaml) · report [cost-by-persona.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/cost-by-persona.md)</small>

## 1. The business problem
- **Where the data goes.** The best model is often a hosted one, and a hosted model abroad is an international transfer of whatever the prompt holds. A conversation about a specific customer's orders should not leave the building; a question about a return policy can.
- **Who pays.** Finance wants to know what each team's questions cost.
- **Lock-in.** Changing a model should not mean changing code.

## 2. Technical context
The model factory supported Ollama and OpenAI by configuration. There was no single place to switch models, fall back between them, or count cost per caller.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| Call each provider SDK from the agent | Fewest moving parts | The choice of model, fallbacks and cost spread across code |
| **A model gateway (LiteLLM proxy) with aliases** (chosen) | One place for models, fallbacks and usage logs; OpenAI-compatible API | Another process to run and pin |
| A routing decision made by the model or the prompt | Flexible | "Switch to the external model" becomes an attack |
| **Routing by the data's classification, decided before the model runs and checked again at the proxy** (chosen) | Personal data never reaches a hosted model; two independent checks | Bounded by the PII detector's recall |

## 4. Decision and why
- **Aliases.**
    - `local-small` is qwen2.5:3b, `local-large` is aya-expanse:8b, `external` is gpt-4o-mini.
    - The fallback goes `local-small → local-large`, never to `external`.
- **Routing.**
    - Before the agent runs, the orchestrator scans everything the model would see (prompt, history, memory notes). If a confidential pseudonym appears, an external alias becomes `local-small`.
    - The trace records `model_route rerouted external → local-small (confidential data: CPF)`.
- **The proxy checks again.** A pre-call hook refuses with 403 any non-local alias whose messages carry a confidential pseudonym. It does not trust the orchestrator.
- **Cost.** The caller's client id goes as the OpenAI `user` field, a callback writes one usage line per call, and `make cost-report` totals them per persona and per model.
- **The proxy is pinned** (`litellm[proxy]==1.109.1`): two PyPI releases in March 2026 carried credential-stealing code. That is supply-chain hygiene applied to the AI stack.
- **Providers.** `ollama`, `openai`, `litellm` and, since P10, `bedrock` (Strands' `BedrockModel`, inference-profile id, one botocore attempt), all chosen by configuration.

## 5. Measured numbers
| What | Value |
|---|---|
| Live run through the proxy (6 calls) | analyst 4 calls / 5,411 prompt tokens; supervisor 2 calls / 3,487 |
| Average seconds per call, local-small on CPU | 51 s |
| Agent eval, qwen2.5:3b vs aya-expanse:8b | task success 0.85 vs 0.65 |
| Attack 7.2 (a confidential conversation sent to `external`) | 403 at the proxy |

## 6. Failure modes
- **The proxy is down:** the orchestrator retries and opens its breaker (ADR 0020).
- **Personal data the detector missed** is not pseudonymized, so it does not trigger the route. The detector's recall (0.97) bounds this rule.
- **No per-persona budgets yet:** virtual keys with budgets need the proxy's database.

## 7. On AWS
- `LLM_PROVIDER=bedrock` with `BEDROCK_MODEL_ID`. Credentials come from the runtime role.
- The routing rule stays. Locally, "external" means a hosted API; on AWS the same rule can keep confidential conversations on a model in-region.
- Cost comes from Bedrock invocation logs or from the same gateway in front of Bedrock.

## 8. How to tell it
- **30 seconds:** "Models are aliases behind a gateway. The data's classification decides where a conversation may run: a conversation with a customer's CPF is rerouted to a local model, and the proxy refuses it again if anything slips. Every call is logged with the persona, so cost per team is one report."
- **2 minutes:**
    - aliases and fallbacks (never to a less trusted place);
    - the two independent checks;
    - why the prompt cannot choose the model;
    - the cost report;
    - the pinned version and why.
- **Deep dive:**
    - which retry lives where: the orchestrator retries the proxy, the proxy falls back between models with `num_retries: 0`;
    - the 8B model was worse than the 3B one at tool calling.

## 9. Likely questions
- **"How do you choose a model?"** On the eval, not on the leaderboard: task success, tool selection, latency and cost on your own cases. Here the smaller model won.
- **"Model tiering?"** Aliases make it a configuration change. The routing rule is tiering by data sensitivity; tiering by difficulty (a cheap model first) fits the same gateway.
- **"What if the gateway is compromised?"** It holds provider keys, so it is pinned, local and behind the egress allowlist. Keys never reach the agents.

## 10. At scale
- Virtual keys per team, with budgets and rate limits.
- Semantic caching.
- Difficulty-based routing (a small model first, escalate on low confidence).
- Provisioned throughput for the steady load.
- Cost alerts.
