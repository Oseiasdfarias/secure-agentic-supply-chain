<p align="center">
<img src="https://img.shields.io/badge/python-3776AB.svg?style=for-the-badge&logo=python&logoColor=white">
<img src="https://img.shields.io/badge/AWS-232F3E.svg?style=for-the-badge">
<img src="https://img.shields.io/badge/Amazon_Bedrock_AgentCore-FF9900.svg?style=for-the-badge">
<img src="https://img.shields.io/badge/MCP-000000.svg?style=for-the-badge&logo=modelcontextprotocol&logoColor=white">
<img src="https://img.shields.io/badge/A2A-5A6B7C.svg?style=for-the-badge">
<img src="https://img.shields.io/badge/OpenSearch-005EB8.svg?style=for-the-badge&logo=opensearch&logoColor=white">
<img src="https://img.shields.io/badge/Keycloak-4D4D4D.svg?style=for-the-badge&logo=keycloak&logoColor=white">
<img src="https://img.shields.io/badge/Valkey-6983FF.svg?style=for-the-badge">
<img src="https://img.shields.io/badge/Ollama-000000.svg?style=for-the-badge&logo=ollama&logoColor=white">
<img src="https://img.shields.io/badge/OpenAI_API-412991.svg?style=for-the-badge">
<img src="https://img.shields.io/badge/FastAPI-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white">
<img src="https://img.shields.io/badge/React-20232A.svg?style=for-the-badge&logo=react&logoColor=white">
<img src="https://img.shields.io/badge/TypeScript-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white">
<img src="https://img.shields.io/badge/Docker-2496ED.svg?style=for-the-badge&logo=docker&logoColor=white">
<img src="https://img.shields.io/badge/Terraform-7B42BC.svg?style=for-the-badge&logo=terraform&logoColor=white">
<img src="https://img.shields.io/badge/pytest-0A9EDC.svg?style=for-the-badge&logo=pytest&logoColor=white">
<img src="https://img.shields.io/badge/uv-DE5FE9.svg?style=for-the-badge&logo=uv&logoColor=white">
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-dark.svg">
    <img alt="Secure Agentic Supply Chain" src="docs/brand/logo-light.svg" width="560">
  </picture>
</h1>

<p align="center">
  <b>A local-first, AgentCore-ready multi-agent system that treats security and LGPD privacy as architecture, not an afterthought.</b>
</p>

<p align="center">
<a href="https://github.com/Oseiasdfarias/secure-agentic-supply-chain/actions/workflows/ci.yml"><img src="https://github.com/Oseiasdfarias/secure-agentic-supply-chain/actions/workflows/ci.yml/badge.svg?branch=develop"></a>
<img src="https://img.shields.io/badge/license-MIT-2BB0C0.svg?style=flat-square">
<img src="https://img.shields.io/badge/status-all_milestones_done-2EA44F.svg?style=flat-square">
<img src="https://img.shields.io/badge/data-100%25_synthetic-56D364.svg?style=flat-square">
<img src="https://img.shields.io/badge/privacy-LGPD_by_design-3B6FE0.svg?style=flat-square">
<img src="https://img.shields.io/badge/threat_model-OWASP_LLM_Top_10_(2025)-E0566B.svg?style=flat-square">
</p>

<p align="center">
  <a href="#why">Why</a>
  • <a href="#architecture">Architecture</a>
  • <a href="#security-by-design">Security by design</a>
  • <a href="#tech-stack">Tech stack</a>
  • <a href="#roadmap">Roadmap</a>
  • <a href="#getting-started">Getting started</a>
</p>

> **Status:** complete (M0–M8). **Documentation site: [oseiasdfarias.github.io/secure-agentic-supply-chain](https://oseiasdfarias.github.io/secure-agentic-supply-chain/)** (also [in Brazilian Portuguese](https://oseiasdfarias.github.io/secure-agentic-supply-chain/pt-BR/)), generated from the [implementation journal](docs/journal/) and the [ADRs](docs/adr/). All six challenges of the AWS lab run locally, each with security added on top: Bedrock-style guardrails with a security trace, Brazilian personal data pseudonymized before the LLM, OAuth2 scopes per tool, memory that holds only pseudonyms, a knowledge base that quarantines poisoned documents, and containers with no route out except an allowlisting egress proxy. [`tests/attacks`](tests/attacks/) turns the threat table into tests.

<p align="center">
  <img src="docs/img/panel-demo.gif" alt="The panel: a prompt injection is blocked before the model; a CPF reaches the model as a pseudonym and the supervisor reveals it; the security trace lists what every layer did" width="900">
</p>
<p align="center"><sub>A prompt injection is blocked before the model. A typed CPF reaches the model only as <code>&lt;CPF_1&gt;</code>, and only the supervisor can reveal it (audited). The security trace lists what every layer did, without values. All data is synthetic.</sub></p>

## Why

This project started from the hands-on exam lab of the **AWS Agentic AI Demonstrated** microcredential, where a supply-chain assistant is built on Amazon Bedrock AgentCore. It has an orchestrator, specialist agents, MCP tools, RAG, memory, OAuth and guardrails. Here the same architecture is rebuilt from scratch, **locally and at zero cloud cost**, to study modern agentic system design in depth. The focus is on the part that usually gets the least attention: **security and personal-data protection** (guardrails, PII detection, pseudonymization vs anonymization, prompt injection, least privilege and network isolation). The agent code is written so it can later be deployed unchanged to AgentCore.

## Architecture

**Local (Docker Compose)**: each AWS service gets an open-source stand-in chosen to stay close to its AWS behaviour, and the default LLM runs on the host with Ollama. Circled letters Ⓐ–Ⓕ mark the lab challenge each component belongs to.

![Local architecture](docs/img/local-architecture.png)

**AWS target (Amazon Bedrock AgentCore)**: the same components mapped to managed services, mirroring the original lab.

![AWS target architecture](docs/img/aws-architecture.png)

| Local component | Role | AWS equivalent | Lab challenge |
|---|---|---|---|
| `web` | React + Vite chat with a live security panel | S3 + CloudFront | — |
| `bff` | Backend-for-frontend: holds client secrets, gets tokens, streams answers (SSE) | API Gateway + Lambda | B |
| `orchestrator` | Strands agent on the `bedrock-agentcore` SDK; runs the security layers | AgentCore Runtime | A, B, C, E |
| `kb-specialist` | RAG specialist exposed over A2A | AgentCore Runtime (A2A) | D |
| `tools-gateway` | MCP server (inventory, suppliers, quality, orders) with per-tool scopes | AgentCore Gateway + Lambda | C |
| `vault` | Valkey: pseudonym ↔ encrypted value, TTL, ACL per service | ElastiCache for Valkey + KMS | A+ |
| `memory` | AgentCore-Memory-like API: events + namespaced long-term records | AgentCore Memory | E |
| `opensearch` + `ingest` | k-NN vector index + chunking/embedding job | Bedrock Knowledge Base + OpenSearch Serverless | D |
| `keycloak` | OAuth2 client credentials, `supplychain/read` and `supplychain/write` scopes | Amazon Cognito | B |
| `egress-proxy` | The only way out of the internal networks, with a domain allowlist | NAT Gateway / VPC endpoints | F |

## Security by design

Every request is designed to cross explicit security layers. The LLM sits **outside** the trust boundary and only ever receives pseudonymized text; tool and specialist results come back through the PII layer before the LLM sees them.

![Request flow with security layers](docs/img/request-flow.png)

Real personal data is confined to the trusted zone, plus the orchestrator's input *until step 3* (the PII layer), where it is replaced by pseudonyms and written to the vault through a write-only account. Everything downstream handles pseudonyms or anonymized data.

![Trust zones](docs/img/trust-zones.png)

Threat model based on the OWASP Top 10 for LLM Applications (2025). Each control is planned together with an automated attack-scenario test; [`tests/attacks/test_threat_table.py`](tests/attacks/test_threat_table.py) has one test per row, and rows owned by later milestones are strict `xfail`s ([ADR 0007](docs/adr/0007-guardrails-and-security-trace.md)):

| Risk | Control | Test |
|---|---|---|
| Direct prompt injection | Heuristic detector behind a port (judge-ready), blocked with the policy message (**implemented in M3**) | Known attack prompts in English and Portuguese are blocked (**tested in M3**) |
| Indirect prompt injection (poisoned RAG document) | Every retrieved chunk passes the guardrail (attacks quarantined, secrets withheld), the rest is delimited as data; the specialist has one read-only tool; PII masked at ingestion (**implemented in M5**) | Both poisoned documents are quarantined on real retrieval and leak nothing (**tested in M5**) |
| PII leakage to an external LLM provider | Pseudonymization before the trust boundary, at the orchestrator (prompt) and the gateway (tool results) (**implemented in M3a**) | No real CPF, CNPJ, phone or name appears in what the agent receives or what any tool returns (**tested in M3a**) |
| PII in logs and memory | Logger and memory receive pseudonymized text only; extracted memories pass the output guardrail and the pseudonymizer (**implemented in M3–M4**) | Scans of logs and of the memory database files find no plaintext PII (**tested in M3–M4**) |
| Excessive agency | OAuth scopes checked per tool, the caller's token forwarded to the gateway, identity taken from the token (**implemented in M2**); revealing real values is a human action restricted to the supervisor persona | A `read`-only token cannot write (**tested in M2**) or reveal |
| Insecure output | Output guardrail: residual PII, regex (`DISC-[A-Z]{3}-\d{4}`), denied words, credentials (**implemented in M3**) | "Project Meridian" and discount codes never leave in plaintext (**tested in M3**) |
| Network exfiltration | One Docker network without a route out (masquerade off); a single egress proxy with a deny-by-default allowlist; the model behind an endpoint relay (**implemented in M6**) | Containers cannot reach the internet directly; unlisted hosts get 403; compose policy checked in CI (**tested in M6**) |

Brazilian identifiers (CPF, CNPJ, CNH, vehicle plates) will be detected with custom Presidio recognizers that **validate check digits**, not just formats. Every entity's handling (mask, pseudonymize, block, allow) is declared in a data-classification policy that the code reads.

### Pseudonymization vs anonymization

The orchestrator replaces each personal value with a stable token such as `<CPF_1>`, so the LLM can still reason about "the same driver" without ever seeing who it is. Tokens are **scoped to the actor** (persona), because long-term memory spans sessions, and they are kept in the vault with their real value encrypted (AES-GCM) and looked up by HMAC. Only the tools gateway and the supervisor's reveal action can turn a token back into data.

Each token's **TTL equals the memory's expiry**. While the token lives, the data is *pseudonymized*: reversible by whoever holds the vault, and still personal data under the LGPD. When it expires, the token can no longer be reversed. That **supports** anonymization, but does not prove it: under LGPD Art. 12, data is anonymized only if the person cannot be re-identified by reasonable means, so records must also be free of quasi-identifiers the detector missed, and vault persistence files and backups must not outlive the TTL.

**Erasure on request** (LGPD Art. 18, VI) does not wait for the TTL. A supervisor sends a CPF to `POST /api/erasures`, and the vault deletes that CPF's mapping for every actor through its HMAC lookup, using a Valkey user that can delete but never read a value. Every `<CPF_n>` left in memory or logs becomes an orphan, and its number is never reused. The call is audited with a receipt, never the CPF ([ADR 0012](docs/adr/0012-erasure-on-request.md)).

## Tech stack

- **Agents:** Python, Strands Agents, `bedrock-agentcore` SDK, A2A
- **Tools:** Model Context Protocol (FastMCP)
- **LLM:** Ollama (local, default) · OpenAI API (demos) · Amazon Bedrock (AWS phase), switchable by configuration
- **Security:** Microsoft Presidio + custom pt-BR recognizers, Valkey vault (TTL, ACL, AES-GCM), Keycloak (OAuth2), egress proxy
- **Retrieval and memory:** OpenSearch k-NN, local embeddings, AgentCore-Memory-like store
- **Frontend:** React 19, Vite, TypeScript, TanStack Query, Tailwind/shadcn; FastAPI BFF with SSE
- **Infrastructure:** Docker Compose (now), Terraform (AWS phase)
- **Code quality:** uv workspace (Clean Architecture per service), ruff, mypy `--strict`, import-linter (architecture rules as tests), pre-commit + gitleaks, GitHub Actions
- **Diagrams:** diagrams as code: Python model → HTML/CSS + ELK.js → headless Chrome

## Roadmap

| Milestone | Deliverable | Lab challenge | Status |
|---|---|---|---|
| M0 | Repository, design, diagrams, synthetic data | — | done |
| M1 | MCP tools server + minimal orchestrator + switchable LLM | C | done |
| M2 | Keycloak + JWT verification + per-tool scopes | B | done |
| M3 | Security layer: guardrails, pt-BR PII, vault, security trace | A (+ extension) | done |
| M4 | AgentCore-style memory | E | done |
| M5 | OpenSearch + ingestion + A2A knowledge-base specialist + poisoned docs | D | done |
| M6 | Isolated networks + egress proxy | F | done |
| M7 | React frontend + BFF, demo GIF, final diagrams | — | done |
| M8 | Documentation site (Astro, GitHub Pages) built from the [implementation journal](docs/journal/) | — | done |

## Getting started

Prerequisites: [uv](https://docs.astral.sh/uv/) and Google Chrome or Chromium (used headless to render the diagrams; set `CHROME=/path/to/chrome` if it is not on `PATH`).

```bash
make check      # everything CI runs: ruff, architecture contracts, mypy --strict, tests
make test       # run the test suite
make diagrams   # regenerate docs/img/*.png
make data       # regenerate the synthetic dataset in data/generated/
```

**Synthetic data:** [`data/generated/`](data/generated/) holds a fictitious Brazilian supply chain: 20 suppliers, 30 drivers, 100 customers, 50 SKUs, 300 orders and 80 inspections. CPF, CNPJ, CNH and plates are generated with valid check digits but are never taken from real records, and a fixed seed makes every run identical. [`data/kb/`](data/kb/) holds 8 knowledge-base documents in Portuguese, including **two deliberately poisoned documents**, one with a visible injection and one hidden in an HTML comment, for the prompt-injection tests. [`manifest.json`](data/kb/manifest.json) lists what each document contains.

### Run locally
Needs Docker, and [Ollama](https://ollama.com/) with `qwen2.5:3b` (`ollama pull qwen2.5:3b`), or an OpenAI key.

```bash
ollama pull bge-m3      # embeddings for the knowledge base
make up                 # .env with random secrets; Keycloak, Valkey, gateway, OpenSearch, kb-specialist,
                        # orchestrator (:8080, POST /invocations, JWT) and the egress proxy, all in containers
make ingest             # chunk, mask and index data/kb into OpenSearch
open http://localhost:8088   # the panel: pick a persona, ask, watch the security trace, reveal as supervisor
make host-firewall      # optional (sudo): containers can't reach services listening on the host
make ask PERSONA=analyst    Q="Which products need to be reordered most urgently?"
make ask PERSONA=analyst    Q="Request a reorder of 50 units of SKU-0013."   # refused: needs supplychain/write
make ask PERSONA=supervisor Q="Request a reorder of 50 units of SKU-0013."   # allowed
make token PERSONA=supervisor   # print a token (OAuth2 client credentials)
make integration        # end-to-end tests with Keycloak, the gateway and the real local model
make down
```

`LLM_PROVIDER=openai` (with `OPENAI_API_KEY` in `.env`) switches the model; the call leaves through the egress proxy, the only allowlisted path to `api.openai.com`. Authentication and per-tool scopes: [ADR 0005](docs/adr/0005-oauth2-jwt-and-per-tool-scopes.md); PII: [ADR 0006](docs/adr/0006-pii-layer.md).

## Diagrams as code

Each diagram is a small data file in [`docs/diagrams/models/`](docs/diagrams/models/) listing its zones, components and arrows. One HTML/CSS page, [`docs/diagrams/view.html`](docs/diagrams/view.html), lays any of them out with [ELK.js](https://eclipse.dev/elk/) (orthogonal edge routing). Open `view.html?d=request-flow` in a browser to see a diagram live, or run `make diagrams` to regenerate the PNGs with headless Chrome. Because the diagrams are data, the tests check the **security story** they tell — for example, that the LLM never calls a tool directly and that tool results return through the PII layer — not just that they render. Icon sources and licenses are listed in [`docs/diagrams/icons/README.md`](docs/diagrams/icons/README.md).

## Design decisions

- [Design document](docs/design.md) (pt-BR): goals, constraints, the approaches considered and why each was chosen.
- [Architecture Decision Records](docs/adr/): one short record per decision: [0001 Local-first, AgentCore-ready](docs/adr/0001-local-first-agentcore-ready.md), [0002 Clean Architecture workspace](docs/adr/0002-clean-architecture-workspace.md), [0003 Quality gates](docs/adr/0003-quality-gates-definition-of-done.md), [0004 MCP tool naming and data minimisation](docs/adr/0004-mcp-tool-naming-and-data-minimisation.md), [0005 OAuth2, JWT and per-tool scopes](docs/adr/0005-oauth2-jwt-and-per-tool-scopes.md), [0006 PII layer](docs/adr/0006-pii-layer.md), [0007 Guardrails and security trace](docs/adr/0007-guardrails-and-security-trace.md), [0008 Memory](docs/adr/0008-memory.md), [0009 Knowledge base and A2A](docs/adr/0009-knowledge-base-and-a2a.md), [0010 Network isolation](docs/adr/0010-network-isolation.md), [0011 Web panel and BFF](docs/adr/0011-web-panel-and-bff.md), [0012 Erasure on request](docs/adr/0012-erasure-on-request.md).
- [Engineering design](docs/superpowers/specs/2026-11-29-engineering-architecture-design.md) (pt-BR): code architecture, patterns, conventions and workflow.
- [Implementation journal](docs/journal/): how each step was built, including dead ends and review findings.

## Disclaimer

All personal data in this repository is **synthetic** (generated with Faker `pt_BR`, with valid check digits, never taken from real people). This is an independent study project. It is not affiliated with or endorsed by Amazon Web Services, and product names and logos belong to their owners.

## License

[MIT](LICENSE)
