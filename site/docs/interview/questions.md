# Question bank by role

The questions that interview guides and job postings for 2026 keep repeating (the research and sources are in the repository: [docs/research](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/research/2026-12-cargos-ia.md)), answered with this project. Each answer is a starting point of about a minute; the linked page has the depth.

## AI Engineer: build it and prove it works

**1. How do you know your agent works?**

- Six eval suites on the production code, with deterministic checks where facts are checkable, and gates that fail on any new failing case.
- For the agent I score five things separately: task success, tool selection, tool arguments, privacy and authorization.

→ [Evals](../decisions/evals.md)

**2. How do you evaluate an agent beyond the final answer?**

- The trajectory: which tools, which arguments, how many calls.
- Whether personal values reached the model: a `cpf` argument must be a `<CPF_n>` token.
- Plus latency and tokens.

→ [Evals](../decisions/evals.md)

**3. A RAG answer is wrong but the right document exists. How do you debug it?**

- Split it into stages:
    - the raw ranking (hit@k): embedding or chunking?
    - the delivered set after screening: quarantine?
    - generation: is the answer grounded?
- My suite reports the first two separately.
- My first hybrid run was worse than k-NN because BM25 indexed only the body.

→ [Retrieval](../decisions/retrieval.md)

**4. Hybrid search: how do you fuse BM25 and vectors?**

- Reciprocal Rank Fusion with k=60, on ranks, so there are no score scales to reconcile and no weights to tune.
- 20 candidates per retriever.

→ [Retrieval](../decisions/retrieval.md)

**5. How do you stop prompt injection?**

- In layers:
    - normalized heuristics, then a model judge in a cascade (recall 0.61 → 0.95);
    - documents screened and quarantined;
    - a read-only specialist;
    - the caller's token;
    - a person approves writes;
    - no route out of the network.
- No single layer is trusted.

→ [Guardrails](../decisions/guardrails.md)

**6. LLM-as-judge: what are its failure modes?**

- It is non-deterministic, it is slow, and it can be targeted by the text it reads.
- Mine answers a closed JSON schema, reads the text framed as data, sits behind a heuristic it cannot override, and is measured on a hold-out set.

→ [Guardrails](../decisions/guardrails.md)

**7. How do you design agent memory?**

- Short-term events and long-term extracted records.
- Recall by meaning, and consolidate near-duplicates with a measured threshold plus an identifier guard.
- Records pass the guardrail (memory poisoning), and erasure covers the vectors.

→ [Memory](../decisions/memory.md)

**8. How do you stop an agent from looping or burning tokens?**

- A budget per question, enforced in the loop: 8 tool calls, 12,000 tokens, 300 s.
- Plus a clear stop message, and evals that track the mean number of tool calls.

→ [Reliability](../decisions/reliability.md)

**9. How do you make tool calls safe to retry?**

- An idempotency key per question, stored with the result for 7 days.
- One retry layer only, with jitter, for transient errors only.

→ [Reliability](../decisions/reliability.md)

**10. What do you trace and monitor?**

- OpenTelemetry spans: model calls with tokens, tool calls, guardrail steps.
- Cost per persona, budget stops, guardrail block rates.
- Content is off by default.

→ [Observability](../decisions/observability.md)

**11. Why not stream tokens to the user?**

- Because the answer must pass the output guardrail first.
- I stream the work (stages and tool names) and send the answer at the end.

→ [Observability](../decisions/observability.md)

**12. How do you choose a model?**

- On my own eval.
- The 3B model beat the 8B one at tool calling (task success 0.85 vs 0.65).

→ [Models](../decisions/models.md)

## AI Architect: decide and govern

**13. Design an agentic system for a regulated domain.**
Follow the [45-minute walk-through](system-design.md):

- the data first;
- the smallest system;
- an agent only per trust boundary;
- writes behind a person;
- evals and gates.

**14. Where does governance live in your design?**

- In code and data, not in documents:
    - a guardrail policy file shared by the local pipeline and the Bedrock Guardrail;
    - a data-classification file that decides routing;
    - a network policy checked in CI;
    - audit events for reveal, erasure and approvals.

→ [Platform](../decisions/platform.md)

**15. How do you handle LGPD (or GDPR) with LLMs?**

- Minimise: tools return views without personal fields.
- Pseudonymize: actor-scoped tokens.
- Keep confidential data local: routing.
- Erase: one link, and memory and vectors with it.
- Reveal only by an audited person.

→ [Privacy](../decisions/privacy.md)

**16. MCP and A2A: why use them?**

- MCP separates tools from the agent and gives one place for authorization. It is also what AgentCore Gateway speaks.
- A2A puts the document specialist behind a protocol boundary, matching its trust boundary.

→ [Tools](../decisions/tools-and-identity.md), [Retrieval](../decisions/retrieval.md)

**17. How do you move this to AWS without a rewrite?**

- Ports at every boundary.
- The Bedrock model and Bedrock Guardrails are adapters, already written and tested with stubs.
- The network, identity and guardrail are Terraform built from the same policy files.
- Two adapters remain.

→ [Platform](../decisions/platform.md)

**18. How do you model the cost of a design decision?**

- Per question: budget ceilings, plus a cost per persona from the gateway's usage log.
- Per decision: for example, the judge costs about 3.6 s per text on CPU, the reranker about 2 minutes, and endpoints about $100 a month.
- Then compare each cost with its measured gain.

→ [Business case](business-case.md)

**19. Build vs buy for guardrails?**

- Own the port, and buy or build the adapter.
- Bedrock Guardrails plugs into the same port as my cascade, so they can be measured on the same 116 cases.

→ [Guardrails](../decisions/guardrails.md)

**20. What would you do differently at scale?**

- Each decision page ends with this. The short list:
    - a vector index for memory, a cross-encoder reranker;
    - virtual keys with budgets, tail-sampled traces;
    - a shared breaker state;
    - one account per environment, with SCPs against internet gateways.

## Hard follow-ups to rehearse

- "Your agent dataset has 20 cases. Is that meaningful?" Yes as a regression gate, no as a benchmark. Say so before they do.
- "Isn't the heuristic guardrail security theatre?" Its recall alone is 0.61. It is the cheap first tier that blocks known families without a model call. Its job in the cascade is cost, not completeness.
- "What breaks first in production?" Latency on CPU, and the guardrail FPR on real traffic: both are measured, and both have a plan.
