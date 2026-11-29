# M0 · 01 — Design: from the AWS lab to a security-first architecture

- **Date:** 2026-11-29
- **Commits:** `6ee9e34` (design committed with the initial skeleton)
- **Lab challenge:** all (A–F)

## Context
The starting point was the hands-on exam lab of the **AWS Agentic AI Demonstrated** microcredential, which was passed with 5 of 6 challenges. The lab's supply-chain assistant had six challenges:

| Challenge | Topic | Result |
|---|---|---|
| A | Bedrock Guardrails | done |
| B | Cognito OAuth M2M | done |
| C | AgentCore Gateway / MCP tool routing | done |
| D | Knowledge Base + A2A specialist runtime | done |
| E | AgentCore Memory | done |
| F | VPC networking for runtimes | not done: time ran out, graded "Needs Improvement" |

The goal of this project is to rebuild that system to:
- understand current agentic architecture;
- go deep on **AI security and personal-data protection**;
- produce a portfolio piece.

## What was built
- [`docs/design.md`](../../design.md) (pt-BR): intent, goals and anti-goals, constraints, the approaches considered, the architecture, the threat model and the milestones M0–M7.
- [ADR 0001](../../adr/0001-local-first-agentcore-ready.md): local first, ready for AgentCore.

## How it works (the design in one paragraph)
**Components.** Everything runs locally in Docker Compose, using open-source stand-ins for each AWS service:
- OpenSearch for the knowledge-base vector store;
- Keycloak for Cognito;
- an AgentCore-Memory-like API on SQLite;
- Valkey as the pseudonym vault;
- an egress proxy for NAT/VPC endpoints.

**Agents.** They use the `bedrock-agentcore` SDK and read their configuration only from environment variables, so the same code can later be deployed to AgentCore unchanged.

**The security core is a pipeline in the orchestrator:**
1. JWT verification;
2. input guardrail;
3. PII → pseudonyms;
4. memory read;
5. LLM, outside the trust boundary;
6. tool dispatch, with scopes checked per tool;
7. A2A to the knowledge-base specialist, whose content is treated as untrusted;
8. output guardrail;
9. memory write;
10. answer plus a security trace.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Scenario: lab supply chain **plus Brazilian PII** (CPF, CNPJ, CNH, plates) | Same as the lab; a new domain (health, support) | The lab has almost no PII. Adding it keeps the link to the lab and makes anonymization real (LGPD). |
| Infra **faithful to AWS** (OpenSearch, Keycloak) | Light (Qdrant + hand-made JWT); light now, faithful later | Teaches what the exam tested (`knn_vector` mapping, real OAuth). It costs disk space, solved by moving the Docker data-root. |
| LLM **switchable by config** (Ollama / OpenAI / Bedrock) | Ollama only; paid API only | Free day to day, good quality for demos. It also creates an explicit trust boundary before the LLM. |
| Demo: **chat + security panel** | Notebooks; both | Shows each security layer acting, live. |
| Frontend **React + Vite + FastAPI BFF** | Streamlit; Next.js; Astro | The client secret must never reach the browser. The BFF is the recommended OAuth pattern. React is the stack the author already uses. |
| Vault in **Valkey** | SQLite; Redis | Native TTL (data minimisation), ACL per service, BSD license, ElastiCache equivalent. |
| Pseudonyms **scoped per actor**, TTL = memory expiry | Per session | Long-term memory spans sessions, so per-session tokens would make old records meaningless. Expiry then turns pseudonymization into (supported) anonymization. |
| Threat model on **OWASP Top 10 for LLM Applications (2025)** | Ad-hoc list | A recognisable reference; each risk maps to a control and a test. |

## Problems and fixes
- **Disk:** `/` had 7.4 GB free, below the author's 20 GB rule for Docker work. Docker's data-root and the Ollama models were moved to a second disk with a script, using rsync, then a systemd `RequiresMountsFor`, then a rollback path.
  - The first run stopped halfway: a container joined another container's network before that container was up.
  - The script was fixed to restart containers in two passes.
- **A builder review of the design** raised eight questions, settled in design §9.1:
  - who de-tokenizes tool arguments: the tools gateway, inside the trusted zone;
  - where identity comes from: two Keycloak personas, *analyst* (read) and *supervisor* (read + write);
  - why reveal is a human action, never an LLM tool;
  - why the request must fail closed if PII detection errors.

## Verification
A design review by an independent "builder" agent. There is no code yet.

## Files
- `docs/design.md`: the full design (pt-BR).
- `docs/adr/0001-local-first-agentcore-ready.md`

## For the docs site
- Open with the lab diagram next to this project's AWS-target diagram: "same system, rebuilt with security first".
- Use one table: challenge A–F → local component → AWS service.
- Explain pseudonymization vs anonymization with the TTL lifecycle.

## Next
The repository skeleton and the diagrams (entry 02).
