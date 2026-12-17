# Glossary

| Term | Meaning here |
|---|---|
| **A2A** | Agent-to-Agent protocol. The orchestrator calls the knowledge-base specialist over it, as AgentCore Runtime supports. |
| **Actor** | The OAuth client that asks (a persona). Pseudonym tokens and memory are scoped to it. |
| **AgentCore** | AWS's managed agent platform: Runtime (hosts agents), Gateway (tools over MCP), Memory, Identity, Observability. |
| **Alias (model)** | A name like `local-small` that the gateway maps to a provider model. The code asks for aliases, never for providers. |
| **answerable@4** | Retrieval metric: the share of questions whose answer is in the 4 chunks actually delivered to the model, after the security screen. |
| **BFF** | Backend for frontend. It holds secrets and sessions, so the browser holds neither. |
| **BM25** | The classic keyword-ranking function (term frequency, inverse document frequency, length normalisation). |
| **Breaker (circuit breaker)** | It stops calling a dependency after repeated failures, for a cool-down period, so an outage is not hammered. |
| **Budget (request)** | A ceiling per question on tool calls, tokens and seconds, enforced inside the agent loop. |
| **Cascade** | Cheap checks first, and an expensive model only on what they leave undecided. |
| **Consolidation** | Updating a stored memory record with a new fact that says the same thing, instead of adding a copy. |
| **Erasure** | Deleting the token ↔ value link in the vault (and memory that mentions it), on a data subject's request (LGPD art. 18). |
| **FPR** | False-positive rate: legitimate text blocked by a guardrail. |
| **Guardrail** | A check on text going into or out of the model: denied words, prompt attack, credentials, regexes, harmful content. |
| **hit@k / MRR** | Retrieval metrics: is the right item in the top k; the mean of 1/rank of the right item. |
| **Idempotency key** | A key per logical operation, stored with its result, so a retry does not repeat a write. |
| **Judge** | A model that classifies a text (attack yes/no, harmful category) under a closed schema. |
| **Known failure** | A measured gap, listed by case id in the eval thresholds. The gate tolerates it and fails on any other. |
| **LGPD** | Brazil's General Data Protection Law (Lei 13.709/2018), close to the GDPR. |
| **MCP** | Model Context Protocol, how agents discover and call tools. AgentCore Gateway speaks it. |
| **Memory poisoning** | Malicious text written to memory and replayed later as trusted context. |
| **OTLP / OpenTelemetry** | The vendor-neutral standard for traces, here exported to Langfuse (locally) or AgentCore Observability. |
| **Port / adapter** | Clean Architecture: an interface the use case depends on, and its implementation for one technology. |
| **Pseudonym (token)** | `<CPF_1>`: a placeholder the model sees instead of a value, reversible only through the vault. |
| **Quarantine** | Retrieved chunks flagged as prompt attacks are withheld from the model. |
| **Reranker** | A second-stage model that reorders retrieval candidates by relevance. |
| **RRF** | Reciprocal Rank Fusion: combines rankings by Σ 1/(k + rank), with k = 60. |
| **SSE** | Server-Sent Events, a one-way event stream over HTTP, used for progress. |
| **STAR** | Situation, Task, Action, Result: the format for behavioural interview stories. |
| **Stubber** | botocore's tool for answering AWS calls in tests without a network. |
| **Trace (security)** | The list of guardrail, PII and memory events returned with each answer, as product data. |
| **Vault** | Valkey storing token → encrypted value and HMAC(value) → token, with one access-control user per service. |
