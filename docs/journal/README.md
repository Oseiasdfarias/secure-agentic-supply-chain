# Implementation journal

A running record of **how** this project was built, written while each step is implemented. It is the raw material for the final documentation site (milestone M8: Astro, hosted on GitHub Pages), so it favours context over polish: why a choice was made, what was tried and dropped, what broke and how it was fixed.

## Conventions
- One entry per completed step, in `docs/journal/<milestone>/NN-<slug>.md`, following [`_template.md`](_template.md).
- Write the entry in the same change set as the work it describes. A step is not done until its entry exists.
- Link to code, tests, ADRs and diagrams instead of pasting large blocks; quote only the snippets worth showing on the site.
- Record dead ends and reversals too (they make the best explanations).
- Dates are absolute (YYYY-MM-DD).

## Index

| Milestone | # | Entry | Date |
|---|---|---|---|
| M0 | 01 | [Design: from the AWS lab to a security-first architecture](m0/01-design.md) | 2026-11-29 |
| M0 | 02 | [Repository, diagrams as code and README](m0/02-repo-diagrams-readme.md) | 2026-11-29 |
| M0 | 03 | [Diagrams v2: HTML/CSS + ELK.js](m0/03-diagrams-html-elk.md) | 2026-11-29 |
| M0 | 04 | [Synthetic Brazilian data and a poisoned knowledge base](m0/04-synthetic-data.md) | 2026-11-29 |
| M0 | 05 | [Publishing: GitHub repo, logo and badges](m0/05-publishing-branding.md) | 2026-11-29 |
| M0 | 06 | [Engineering foundation: Clean Architecture workspace and quality gates](m0/06-engineering-foundation.md) | 2026-11-29 |
| M1 | 01 | [Tools gateway: the MCP server over the supply-chain data](m1/01-tools-gateway.md) | 2026-11-29 |
| M1 | 02 | [Orchestrator: an AgentCore-compatible agent with a switchable LLM](m1/02-orchestrator.md) | 2026-11-29 |
| M2 | 01 | [Keycloak, client credentials and JWT verification](m2/01-keycloak-and-jwt.md) | 2026-11-29 |
| M2 | 02 | [Per-tool scopes, token forwarding and the first write tool](m2/02-per-tool-scopes.md) | 2026-11-29 |
| M3 | 01 | [Detecting Brazilian personal data](m3/01-pii-detection.md) | 2026-11-29 |
| M3 | 02 | [The pseudonym vault: Valkey, AES-GCM, HMAC, TTL and ACL](m3/02-vault.md) | 2026-11-29 |
| M3 | 03 | [Pseudonymization at both hops](m3/03-pseudonymization-boundaries.md) | 2026-11-29 |
| M3 | 04 | [Guardrails: the Bedrock policy, locally](m3/04-guardrails.md) | 2026-11-29 |
| M3 | 05 | [Security trace, anonymized logs and the attack suite](m3/05-security-trace-and-attacks.md) | 2026-11-29 |
| M4 | 01 | [Memory that remembers people without knowing who they are](m4/01-memory.md) | 2026-11-29 |
| M5 | 01 | [A knowledge base that distrusts its own documents](m5/01-knowledge-base-and-a2a.md) | 2026-11-29 |
| M6 | 01 | [Nothing leaves except through one door](m6/01-network-isolation.md) | 2026-11-29 |
| M7 | 01 | [A panel that shows the security working](m7/01-panel-and-bff.md) | 2026-11-29 |
| M8 | 01 | [A documentation site that explains the system](m8/01-docs-site.md) | 2026-11-30 |
| M9 | 01 | [Erasure on request](m9/01-erasure-on-request.md) | 2026-11-30 |
| M9 | 02 | [The documentation site in Brazilian Portuguese](m9/02-docs-in-portuguese.md) | 2026-11-30 |
| M9 | 03 | [One set of diagrams, compact for the README](m9/03-compact-readme-diagrams.md) | 2026-11-30 |
| M9 | 04 | [Can the audit trail link an event back to the person?](m9/04-audit-linkability.md) | 2026-12-01 |
| M9 | 05 | [Erasure cleans the memory too](m9/05-erasure-cleans-memory.md) | 2026-12-01 |
| M9 | 06 | [A business section for the documentation site](m9/06-business-section.md) | 2026-12-01 |
| M10 | 01 | [Diagrams that read like architecture](m10/01-professional-diagrams.md) | 2026-12-16 |
| M10 | 02 | [Measuring the judgement calls](m10/02-offline-evals.md) | 2026-12-16 |
| M10 | 03 | [A model behind the guardrail, and what it costs](m10/03-model-guardrails.md) | 2026-12-16 |
| M10 | 04 | [One question, one trace](m10/04-observability.md) | 2026-12-17 |
| M10 | 05 | [A ceiling on every question](m10/05-request-budget.md) | 2026-12-17 |
| M10 | 06 | [A person approves every write](m10/06-human-approval.md) | 2026-12-17 |
| M10 | 07 | [Idempotent writes and a queue worker](m10/07-async-and-idempotency.md) | 2026-12-17 |
| M10 | 08 | [Retry, circuit breaker and a reserve model](m10/08-resilience.md) | 2026-12-17 |
| M10 | 09 | [A model gateway and routing by data classification](m10/09-model-gateway.md) | 2026-12-17 |
| M10 | 10 | [Streaming the work, not the words](m10/10-streaming.md) | 2026-12-17 |
| M10 | 11 | [Hybrid retrieval and a reranker, measured](m10/11-hybrid-retrieval.md) | 2026-12-17 |
| M10 | 12 | [Semantic memory and consolidation, measured](m10/12-semantic-memory.md) | 2026-12-17 |
| M10 | 13 | [The AWS path made real, without an AWS account](m10/13-bedrock-local.md) | 2026-12-17 |
| M10 | 14 | [Memory belongs to a person: saved conversations and operators](m10/14-people-and-conversations.md) | 2026-12-17 |
| M10 | 15 | [An approval is a record: the decision and the order in one step](m10/15-approval-records.md) | 2026-12-20 |
| M10 | 16 | [One owner per session: claims with a fencing token](m10/16-task-claims.md) | 2026-12-20 |
