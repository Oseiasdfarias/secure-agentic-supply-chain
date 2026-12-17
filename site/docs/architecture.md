---
hide:

  - navigation
---

# Architecture

The system is split into services along trust boundaries: a service that sees real personal data never also talks to the model, and the reverse. Each service is a small application built the same way. Its use cases depend only on interfaces (ports), and adapters plug in the frameworks (Strands, MCP, FastAPI, OpenSearch, Valkey). That keeps the security logic testable without any of them, and makes the AWS move a matter of swapping adapters.

## System context

Who uses the system and which outside systems it depends on (C4, level 1). The diagrams below zoom in: containers (level 2), then the agents (level 3, on the [Agentic AI](agentic-ai.md) page).

{{diagram:context}}

## Local architecture

Each AWS service from the lab has an open-source stand-in that behaves the same way. The model runs on the host with Ollama, or on a hosted API through the egress proxy.

{{diagram:containers}}

<small>Legend: red outline = security control or trust boundary · dashed outline = external or optional · cylinder = data store · dotted arrow = optional or asynchronous. Orchestrator, gateway and specialist also verify every JWT against Keycloak's published keys (JWKS); those arrows are left out.</small>

## Components

| Component | What it does | Lab challenge |
|---|---|---|
| **Panel** | React chat with a persona switch, the security trace of each answer, and reveal buttons for the supervisor. No secrets in the browser. | — |
| **BFF** | Holds the personas' client secrets, gets tokens, keeps server-side sessions, calls the orchestrator, performs the audited reveal and the erasure on request. | B |
| **Orchestrator** | The main agent. Verifies tokens, runs the guardrails and the pseudonymizer, recalls and stores memory, and calls tools and the specialist. Speaks the AgentCore Runtime HTTP contract. | A, B, C, E |
| **Tools gateway** | An MCP server with the business tools (inventory, suppliers, quality, orders). It checks a scope per tool, resolves pseudonyms for the queries, and pseudonymizes results. | C |
| **KB specialist** | A second agent, exposed over A2A, that answers from company documents through hybrid search (BM25 + k-NN, fused by RRF) with untrusted-input handling. | D |
| **Vector store** | OpenSearch with the k-NN plugin, using the same index mapping as the lab's Bedrock knowledge base, plus a keyword field (`brazilian` analyzer) for BM25. | D |
| **Vault** | Valkey holding token ↔ encrypted value, with a separate access-control user per service. | A (extension) |
| **Memory** | A store shaped like the AgentCore Memory API: events per actor and session, and long-term records in namespaces. | E |
| **Identity provider** | Keycloak with OAuth2 client credentials and the scopes `supplychain/read` and `supplychain/write`. | B |
| **Egress proxy** | The only way out of the private network, with an allowlist of two destinations. | F |
| **Model gateway** | A LiteLLM proxy with model aliases. It routes a conversation with confidential data to a local model, refuses it again at the proxy, and logs tokens and cost per persona ([Models](decisions/models.md)). | — |
| **Approvals** | Pending writes in the tools gateway, completed only by a person with the approve scope who signed in to the panel ([Tools and identity](decisions/tools-and-identity.md)). | B |
| **Worker** | Runs queued questions asynchronously; idempotency keys make re-runs safe ([Reliability](decisions/reliability.md)). | — |
| **Telemetry** | OpenTelemetry spans to Langfuse, content off by default ([Observability](decisions/observability.md)). | — |

## Trust zones

Real personal data exists in only a few places: the user's question until the pseudonymizer replaces it, the vault (encrypted), the business data behind the tools gateway, and the supervisor's screen after a reveal. Everything on the model's side of the boundary handles pseudonyms or masked text.

{{diagram:data-flow}}

<small>Legend: red outline = security control or trust boundary · dashed outline = external or optional · cylinder = data store · dotted arrow = optional or asynchronous. Orchestrator, gateway and specialist also verify every JWT against Keycloak's published keys (JWKS); those arrows are left out.</small>

## Request flow with the security layers

The [How it works](how-it-works.md) page follows one question through every layer, step by step.

## Networks

All services sit on one Docker network with **no route to the internet**. Address translation is turned off for it, and outbound DNS is closed. Only the egress proxy is also attached to a second network with internet access, and it lets requests through to exactly two destinations: the model endpoint and the OpenAI API (HTTPS only). The proxy is the local equivalent of the lab's private subnets with VPC endpoints.

## Clean Architecture in every service

```
service/
  application/   use cases, domain rules, ports (interfaces) — no framework imports
  adapters/      Strands, MCP, FastAPI, OpenSearch, Valkey, Keycloak, SQLite …
  main.py        composition root: reads settings, wires adapters into use cases
```

An import-linter configuration enforces this in CI: the application layer of each service may not import any framework, services may not import each other, and the shared security package is a library, not a service. The same rules keep the AWS path open. Moving memory to AgentCore Memory, or the vector store to OpenSearch Serverless, means writing an adapter for an existing port.
