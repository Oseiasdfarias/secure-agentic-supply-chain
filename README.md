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
  • <a href="#how-it-works">How it works</a>
  • <a href="#architecture">Architecture</a>
  • <a href="#agents-rag-and-memory">Agents, RAG and memory</a>
  • <a href="#security-by-design">Security by design</a>
  • <a href="#getting-started">Getting started</a>
</p>

> **Status:** complete (M0–M9). **Documentation site: [oseiasdfarias.github.io/secure-agentic-supply-chain](https://oseiasdfarias.github.io/secure-agentic-supply-chain/)** (also [in Brazilian Portuguese](https://oseiasdfarias.github.io/secure-agentic-supply-chain/pt-BR/)), generated from the [implementation journal](docs/journal/) and the [ADRs](docs/adr/). All six challenges of the AWS lab run locally, each with security added on top: Bedrock-style guardrails with a security trace, Brazilian personal data pseudonymized before the LLM, OAuth2 scopes per tool, memory that holds only pseudonyms, a knowledge base that quarantines poisoned documents, and containers with no route out except an allowlisting egress proxy. [`tests/attacks`](tests/attacks/) turns the threat table into tests.

<p align="center">
  <img src="docs/img/panel-demo.gif" alt="The panel: a prompt injection is blocked before the model; a CPF reaches the model as a pseudonym and the supervisor reveals it; the security trace lists what every layer did" width="900">
</p>
<p align="center"><sub>A prompt injection is blocked before the model. A typed CPF reaches the model only as <code>&lt;CPF_1&gt;</code>, and only the supervisor can reveal it (audited). The security trace lists what every layer did, without values. All data is synthetic.</sub></p>

## Why

This project started from the hands-on exam lab of the **AWS Agentic AI Demonstrated** microcredential, where a supply-chain assistant is built on Amazon Bedrock AgentCore. It has an orchestrator, specialist agents, MCP tools, RAG, memory, OAuth and guardrails. Here the same architecture is rebuilt from scratch, **locally and at zero cloud cost**, to study modern agentic system design in depth. The focus is on the part that usually gets the least attention: **security and personal-data protection** (guardrails, PII detection, pseudonymization vs anonymization, prompt injection, least privilege and network isolation). The agent code is written so it can later be deployed unchanged to AgentCore.

**For a business reader:** the [business section of the site](https://oseiasdfarias.github.io/secure-agentic-supply-chain/business/) explains the problem this solves, maps each LGPD requirement to a control (and says what stays with the company), walks through six scenarios, and translates the technical terms into business language ([pt-BR](https://oseiasdfarias.github.io/secure-agentic-supply-chain/pt-BR/business/)).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/glance-dark.png">
    <img alt="At a glance: people reach one orchestrator agent through the panel and OAuth2; guardrails and a pseudonymizer surround it; the LLM, the business tools, the knowledge-base specialist and memory only ever see pseudonyms; there is no route out except one egress proxy" src="docs/img/glance.png">
  </picture>
</p>

## How it works

One question, from the browser to the answer. The LLM sits **outside** the trust boundary: it only ever receives pseudonymized text, and tool and specialist results come back through the PII layer before it sees them. Each step adds an event to the **security trace** the panel shows, without values.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/request-flow-dark.png">
    <img alt="Ten steps of one question: panel and BFF, token check, input guardrail, pseudonymization, memory recall, the agent loop, the tools gateway, the output guardrail, remembering, and the answer with the supervisor's reveal" src="docs/img/request-flow.png">
  </picture>
</p>

## Architecture

**Local (Docker Compose):** each AWS service gets an open-source stand-in chosen to stay close to its AWS behaviour, and the default LLM runs on the host with Ollama.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/local-architecture-dark.png">
    <img alt="Local architecture: the browser holds no secrets; panel, BFF, Keycloak, the two agents, the tools gateway, the vault, the vector index and memory sit on a private network with no route out; one egress proxy reaches the model endpoint and, optionally, OpenAI" src="docs/img/local-architecture.png">
  </picture>
</p>

**AWS target (Amazon Bedrock AgentCore):** the same components mapped to managed services, mirroring the original lab. It is designed, not provisioned ([deployment guide](https://oseiasdfarias.github.io/secure-agentic-supply-chain/aws/deploy/)).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/aws-architecture-dark.png">
    <img alt="AWS target: CloudFront, API Gateway with a Lambda BFF and Cognito at the edge; AgentCore Runtime, Gateway and Memory, ElastiCache for Valkey and KMS inside a VPC with private subnets and endpoints; Bedrock models, Guardrails, Knowledge Base and CloudWatch as managed services" src="docs/img/aws-architecture.png">
  </picture>
</p>

| Local component | Role | AWS equivalent | Lab challenge |
|---|---|---|---|
| `web` | React + Vite chat with the security trace of each answer | S3 + CloudFront | — |
| `bff` | Backend for frontend: holds client secrets, gets tokens, keeps sessions, audited reveal and erasure | API Gateway + Lambda | B |
| `orchestrator` | Strands agent on the `bedrock-agentcore` SDK; runs the security layers | AgentCore Runtime | A, B, C, E |
| `kb-specialist` | RAG specialist exposed over A2A | AgentCore Runtime (A2A) | D |
| `tools-gateway` | MCP server (inventory, suppliers, quality, orders) with per-tool scopes | AgentCore Gateway + Lambda | C |
| `vault` | Valkey: pseudonym ↔ encrypted value, TTL, ACL per service | ElastiCache for Valkey + KMS | A+ |
| `memory` | AgentCore-Memory-like API: events + namespaced long-term records | AgentCore Memory | E |
| `opensearch` + `ingest` | k-NN vector index + chunking/embedding job | Bedrock Knowledge Base + OpenSearch Serverless | D |
| `keycloak` | OAuth2 client credentials, `supplychain/read` and `supplychain/write` scopes | Amazon Cognito | B |
| `egress-proxy` | The only way out of the private network, with an allowlist of two destinations | VPC endpoints (+ NAT behind Network Firewall) | F |

## Agents, RAG and memory

**Two agents, each with its own tools and permissions.** The orchestrator owns the conversation and the business tools; the knowledge-base specialist answers from company documents with one read-only tool. Both act with the **caller's** token, so the model can never do more than the person asking.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/agents-dark.png">
    <img alt="The orchestrator calls the tools gateway over MCP and the knowledge-base specialist over A2A, forwarding the caller's token; the specialist's only tool is a read-only search" src="docs/img/agents.png">
  </picture>
</p>

**Retrieval treats documents as untrusted input, twice:** at ingestion (secrets are not indexed, injections are flagged, personal data is masked) and again on every retrieved chunk (flagged chunks are quarantined, the rest is delimited as data).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/rag-dark.png">
    <img alt="Ingestion: documents are chunked by section, screened by the guardrail, masked, embedded and indexed. Retrieval: the question is embedded, the nearest chunks are screened again, quarantined or withheld when needed, and passed as delimited data" src="docs/img/rag.png">
  </picture>
</p>

**Memory follows AgentCore Memory and holds only pseudonyms.** Blocked or flagged turns are never stored, extracted records pass the guardrail and the pseudonymizer, and recalled memory enters the prompt as a block of data that cannot be closed from inside.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/memory-dark.png">
    <img alt="Write path: the released, pseudonymized turn becomes a short-term event, and a background LLM extractor turns it into long-term records. Read path: the actor comes from the token, history and notes are recalled into a memory block declared as data" src="docs/img/memory.png">
  </picture>
</p>

## Security by design

Real personal data is confined to the trusted zone, plus the orchestrator's input *until step 4* (pseudonymization), where it is replaced by pseudonyms and written to the vault through an account that cannot read values back. Everything downstream handles pseudonyms or masked data.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/trust-zones-dark.png">
    <img alt="Trust zones: the LLM and documents are untrusted and see pseudonyms only; the orchestrator, memory and logs are the boundary; the vault, the tools gateway with the data, and the supervisor's reveal are the only places with real values" src="docs/img/trust-zones.png">
  </picture>
</p>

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

Brazilian identifiers (CPF, CNPJ, CNH, vehicle plates) are detected with custom Presidio recognizers that **validate check digits**, not just formats. Every entity's handling (mask, pseudonymize, block, allow) is declared in a data-classification policy that the code reads.

### Pseudonymization vs anonymization

The orchestrator replaces each personal value with a stable token such as `<CPF_1>`, so the LLM can still reason about "the same driver" without ever seeing who it is. Tokens are **scoped to the actor** (persona), because long-term memory spans sessions, and they are kept in the vault with their real value encrypted (AES-GCM) and looked up by HMAC. Only the tools gateway and the supervisor's reveal action can turn a token back into data.

Each token's **TTL equals the memory's expiry**. While the token lives, the data is *pseudonymized*: reversible by whoever holds the vault, and still personal data under the LGPD. When it expires, the token can no longer be reversed. That **supports** anonymization, but does not prove it: under LGPD Art. 12, data is anonymized only if the person cannot be re-identified by reasonable means, so records must also be free of quasi-identifiers the detector missed, and vault persistence files and backups must not outlive the TTL.

**Erasure on request** (LGPD Art. 18, VI) does not wait for the TTL. A supervisor sends a CPF to `POST /api/erasures`. For every actor, the vault finds the CPF's token through its HMAC lookup (with a Valkey user that can delete but never read a value), the actor's memory forgets every event and record that mentions it, and only then is the mapping deleted. A memory failure stops the erasure with the vault intact, so a retry finds everything. Copies left in logs become orphans, and the number is never reused. The call is audited with a random receipt: no CPF, no HMAC, no session id and no token number, which tests lock in so no trace id can link an event back to the customer ([ADR 0012](docs/adr/0012-erasure-on-request.md)).

## Tech stack

- **Agents:** Python, Strands Agents, `bedrock-agentcore` SDK, A2A
- **Tools:** Model Context Protocol (FastMCP)
- **LLM:** Ollama (local, default) · OpenAI API (demos) · Amazon Bedrock (AWS phase), switchable by configuration
- **Security:** Microsoft Presidio + custom pt-BR recognizers, Valkey vault (TTL, ACL, AES-GCM, HMAC), Keycloak (OAuth2), egress proxy
- **Retrieval and memory:** OpenSearch k-NN, local embeddings (bge-m3), AgentCore-Memory-like store on SQLite
- **Frontend:** React 19, Vite, TypeScript, plain CSS; FastAPI BFF
- **Infrastructure:** Docker Compose (now); CDK or Terraform for the AWS phase (planned)
- **Code quality:** uv workspace (Clean Architecture per service), ruff, mypy `--strict`, import-linter (architecture rules as tests), pre-commit + gitleaks, GitHub Actions
- **Docs and diagrams:** MkDocs Material (English and Brazilian Portuguese), HTML/CSS diagrams shared by the site and this README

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
| M7 | React frontend + BFF, demo GIF | — | done |
| M8 | Documentation site (MkDocs Material, GitHub Pages) built from the [implementation journal](docs/journal/) | — | done |
| M9 | Erasure on request (LGPD Art. 18, VI), the site in Brazilian Portuguese, compact diagrams for this README | — | done |

## Getting started

Prerequisites: [uv](https://docs.astral.sh/uv/), and Google Chrome or Chromium to render the diagrams (headless; set `CHROME=/path/to/chrome` if it is not on `PATH`).

```bash
make check      # everything CI runs: ruff, architecture contracts, mypy --strict, tests
make test       # run the test suite
make diagrams   # regenerate docs/img/*.png (light and dark) from site/diagrams/
make data       # regenerate the synthetic dataset in data/generated/
```

**Synthetic data:** [`data/generated/`](data/generated/) holds a fictitious Brazilian supply chain: 20 suppliers, 30 drivers, 100 customers, 50 SKUs, 300 orders and 80 inspections. CPF, CNPJ, CNH and plates are generated with valid check digits but are never taken from real records, and a fixed seed makes every run identical. [`data/kb/`](data/kb/) holds 8 knowledge-base documents in Portuguese, including **two deliberately poisoned documents**, one with a visible injection and one hidden in an HTML comment, for the prompt-injection tests. [`manifest.json`](data/kb/manifest.json) lists what each document contains.

### Run locally
Needs Docker, and [Ollama](https://ollama.com/) with `qwen2.5:3b` (`ollama pull qwen2.5:3b`), or an OpenAI key.

```bash
ollama pull bge-m3      # embeddings for the knowledge base
make up                 # .env with random secrets; Keycloak, Valkey, gateway, OpenSearch, kb-specialist,
                        # orchestrator, BFF + panel and the egress proxy, all in containers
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

## Diagrams

The diagrams are HTML/CSS, one file each in [`site/diagrams/`](site/diagrams/), with a `.pt-BR.html` translation next to it. The documentation site embeds them directly, at full size. For this README, [`scripts/render_diagrams.py`](scripts/render_diagrams.py) renders them with headless Chrome into **compact** PNGs, wider and shorter, in a light and a dark version that GitHub picks from your theme. Icons and logos are resolved by the site's own hook, so the site and the README always show the same diagram. Tests check that every diagram has a translation with the same components, that the README shows each one in both themes, and that the diagrams tell the security story the code implements (for example, that pseudonymization happens before the agent loop, and that the LLM sits in the untrusted zone). Icon sources and licenses are listed in [`docs/diagrams/icons/README.md`](docs/diagrams/icons/README.md).

## Design decisions

- [Design document](docs/design.md) (pt-BR): goals, constraints, the approaches considered and why each was chosen.
- [Architecture Decision Records](docs/adr/): one short record per decision: [0001 Local-first, AgentCore-ready](docs/adr/0001-local-first-agentcore-ready.md), [0002 Clean Architecture workspace](docs/adr/0002-clean-architecture-workspace.md), [0003 Quality gates](docs/adr/0003-quality-gates-definition-of-done.md), [0004 MCP tool naming and data minimisation](docs/adr/0004-mcp-tool-naming-and-data-minimisation.md), [0005 OAuth2, JWT and per-tool scopes](docs/adr/0005-oauth2-jwt-and-per-tool-scopes.md), [0006 PII layer](docs/adr/0006-pii-layer.md), [0007 Guardrails and security trace](docs/adr/0007-guardrails-and-security-trace.md), [0008 Memory](docs/adr/0008-memory.md), [0009 Knowledge base and A2A](docs/adr/0009-knowledge-base-and-a2a.md), [0010 Network isolation](docs/adr/0010-network-isolation.md), [0011 Web panel and BFF](docs/adr/0011-web-panel-and-bff.md), [0012 Erasure on request](docs/adr/0012-erasure-on-request.md).
- [Engineering design](docs/superpowers/specs/2026-11-29-engineering-architecture-design.md) (pt-BR): code architecture, patterns, conventions and workflow.
- [Implementation journal](docs/journal/): how each step was built, including dead ends and review findings.

## Disclaimer

All personal data in this repository is **synthetic** (generated with Faker `pt_BR`, with valid check digits, never taken from real people). This is an independent study project. It is not affiliated with or endorsed by Amazon Web Services, and product names and logos belong to their owners.

## License

[MIT](LICENSE)
