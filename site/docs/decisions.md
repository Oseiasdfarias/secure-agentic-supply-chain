---
hide:

  - navigation
---

# Decisions and limitations

Each architecture decision has its own page, told twice: as a **business** problem (risk, cost, LGPD) and as a **technical** choice (options, measurements, failure modes, the AWS form). Each page ends with three things:

- how to tell the decision in 30 seconds, in 2 minutes and in depth;
- the questions an interviewer is likely to ask, with answers;
- what I would change at scale.

The 25 ADRs behind them are in the repository's [docs/adr](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/).

| Page | The decision in one line | ADRs |
|---|---|---|
| [How we know it works](decisions/evals.md) | Eval suites on the production code, with gates that fail on any new failing case | 0014 |
| [Guardrails](decisions/guardrails.md) | Heuristics first, then a model judge in a cascade; Bedrock Guardrails behind the same port | 0007, 0015, 0025 |
| [Privacy by design](decisions/privacy.md) | Actor-scoped pseudonyms, resolved at the edge; erasure deletes one link | 0006, 0012 |
| [Tools and identity](decisions/tools-and-identity.md) | The caller's token at every hop, a scope per tool, a person approves writes | 0004, 0005, 0018 |
| [Retrieval](decisions/retrieval.md) | A read-only specialist over A2A; BM25 + k-NN fused by RRF; the reranker behind the guardrail | 0009, 0023 |
| [Memory](decisions/memory.md) | The AgentCore Memory shape; semantic recall; consolidation guarded by identifiers | 0008, 0024, 0026 |
| [Reliability and cost control](decisions/reliability.md) | A budget per question, one retry layer, breakers, idempotent writes | 0017, 0019, 0020 |
| [Models](decisions/models.md) | Aliases behind a gateway; the data's classification decides where it may run | 0021, 0025 |
| [Observability and streaming](decisions/observability.md) | OpenTelemetry to Langfuse; stream the work, show the answer only after the guardrail | 0016, 0022 |
| [Platform](decisions/platform.md) | Local first, AgentCore-ready; no route out; the AWS side as Terraform | 0001, 0002, 0003, 0010, 0011, 0025 |

## Principles that run through all of them

- **The network and the code enforce security, not the prompt.** A manipulated agent meets a closed network, a scoped token and a person who approves writes.
- **Measure before you trust.**
    - The memory threshold, the guardrail cascade and the choice of reranker were all decided by an eval.
    - Two of them came out differently than planned: the 0.9 threshold merged two suppliers, and the reranker lost a case.
- **Degrade conveniences, fail security closed.** Memory, the judge, the reranker and telemetry degrade, while the vault and identity fail closed.
- **Write each policy once.** The guardrail YAML builds the local pipeline and the Bedrock Guardrail; the network YAML feeds Terraform and its test.
- **Ports at every boundary.** The Bedrock model and guardrails arrived as adapters, without touching a use case.

## Known limitations

- **A small local model.**
    - qwen2.5:3b on a CPU takes 18 s at p50 and over 5 minutes at p95, and sometimes answers without a tool.
    - Its task success on the agent eval is 0.85.
    - A hosted model needs no code change; confidential conversations still stay local.
- **The guardrails are not perfect.**
    - Heuristic recall is 0.61.
    - The cascade reaches 0.95, at about 3.6 s per checked text on CPU.
    - Three attacks pass every variant, and they are listed as known failures.
- **Name detection** over-masks some capitalised Portuguese words and can miss an unusual name. Brazilian identifiers are reliable, because their check digits are validated.
- **Erasure covers the CPF mapping** and every memory record that mentions it, with its vectors. The same person's name, phone or e-mail tokens expire with their TTL.
- **Memory does not resolve contradictions.** "Prefers tables" and "prefers charts" both stay.
- **The AWS deployment is code-validated, not provisioned.**
    - The Bedrock model and guardrails are written and tested offline.
    - Network, Cognito, the guardrail, ECR and IAM are Terraform.
    - Still to do: the AgentCore Memory and Knowledge Base adapters, and AgentCore in the IaC (AWS provider 6.x).
- **Panel sessions live in the BFF's memory.** People sign in with Keycloak (OIDC code flow with PKCE); production needs a shared session store.
- **The host firewall rule** that keeps containers away from host services needs root and does not survive a reboot.

## Roadmap

- The two remaining AWS adapters, AgentCore in Terraform, and a deploy with the guardrails eval run against Bedrock Guardrails.
- A trained prompt-attack classifier as a cheaper tier in the cascade.
- Contradiction handling in memory.
- Virtual keys with budgets per persona at the model gateway.
- An OTLP collector inside the private network, with tail sampling.
- A shared session store for the BFF, so it can run as more than one replica.
