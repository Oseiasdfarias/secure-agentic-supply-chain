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
  <img src="docs/img/panel-demo.gif" alt="The panel: sign-in through Keycloak; a prompt injection is blocked before the model; a CPF reaches the model as a pseudonym and the supervisor reveals it; a reorder waits for a person to approve it; the security trace lists what every layer did; the conversation survives a reload; an administrator manages the operators" width="900">
</p>
<p align="center"><sub>A supervisor signs in through Keycloak. A prompt injection is blocked before the model. A typed CPF reaches the model only as <code>&lt;CPF_1&gt;</code>, and only the supervisor can reveal it (audited). A reorder the agent asks for waits in the approvals rail until a person decides. The conversation is still there after a reload, with pseudonyms only. An administrator manages the operators and sees no data. The security trace lists what every layer did, without values. All data is synthetic. Re-recorded with <code>make demo-gif</code>.</sub></p>

## Why

This project started from the hands-on exam lab of the **AWS Agentic AI Demonstrated** microcredential, where a supply-chain assistant is built on Amazon Bedrock AgentCore. It has an orchestrator, specialist agents, MCP tools, RAG, memory, OAuth and guardrails. Here the same architecture is rebuilt from scratch, **locally and at zero cloud cost**, to study modern agentic system design in depth. The focus is on the part that usually gets the least attention: **security and personal-data protection** (guardrails, PII detection, pseudonymization vs anonymization, prompt injection, least privilege and network isolation). The agent code is written so it can later be deployed unchanged to AgentCore.

**For a business reader:** the [business section of the site](https://oseiasdfarias.github.io/secure-agentic-supply-chain/business/) explains the problem this solves, maps each LGPD requirement to a control (and says what stays with the company), walks through six scenarios, and translates the technical terms into business language ([pt-BR](https://oseiasdfarias.github.io/secure-agentic-supply-chain/pt-BR/business/)).

<!-- diagram:context -->

```mermaid
%% C4 · Level 1 · System context
flowchart LR
    analyst(["<b>Analyst</b><br/>[Person]<br/>Asks about stock, orders,<br/>suppliers and policies"])
    supervisor(["<b>Supervisor</b><br/>[Person]<br/>Also reorders stock, reveals<br/>pseudonyms and erases data"])
    system["<b>Secure Agentic Supply Chain</b><br/>[Software system]<br/>Agents answer with tools and documents,<br/>behind guardrails and a pseudonymizer"]
    llm["<b>LLM provider</b><br/>[External system]<br/>Ollama on the host, or the OpenAI API"]
    erp[("<b>Business data</b><br/>[External system]<br/>Stock, orders, suppliers, customers")]
    docs[("<b>Company documents</b><br/>[External system]<br/>Policies, procedures, contracts")]

    analyst -->|"Asks questions<br/>HTTPS"| system
    supervisor -->|"Asks, reveals, erases<br/>HTTPS"| system
    system -->|"Pseudonymized text only<br/>HTTPS via the egress proxy"| llm
    system -->|"Reads, requests reorders"| erp
    system -->|"Indexes and searches<br/>masked, screened"| docs

    classDef default fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef ext fill:transparent,stroke:#8f8f8f,stroke-width:1.5px,stroke-dasharray:5 4
    class llm,erp,docs ext
    style system stroke:#e0566b,stroke-width:2.5px
```

<!-- /diagram -->

## How it works

One question, from the browser to the answer. The LLM sits **outside** the trust boundary: it only ever receives pseudonymized text, and tool and specialist results come back through the PII layer before it sees them. Each step adds an event to the **security trace** the panel shows, without values.

<!-- diagram:request-flow -->

```mermaid
%% One question, end to end: "Which orders does CPF 529.982.247-25 have?"
%%{init: {"sequence": {"mirrorActors": false, "showSequenceNumbers": true}}}%%
sequenceDiagram
    autonumber
    actor U as Analyst
    box Trusted · real values
        participant B as BFF
        participant K as Keycloak
    end
    box Boundary · pseudonymizes
        participant O as Orchestrator
        participant M as Memory
    end
    box rgba(224,86,107,0.10) Untrusted · pseudonyms only
        participant L as LLM
    end
    box Trusted · real values
        participant G as Tools gateway
        participant V as Vault
    end

    U->>B: question with the CPF (session cookie)
    B->>K: client credentials (persona secret)
    K-->>B: JWT, scope supplychain/read
    B->>O: question + Bearer JWT
    Note over O: verify the JWT (JWKS)<br/>actor from the token
    Note over O: input guardrail
    alt prompt attack
        O-->>B: fixed policy message, the model is never called
    end
    O->>V: CPF, encrypted (write-only user)
    Note over O: CPF becomes #lt;CPF_1#gt;
    O->>M: recall (actor, session)
    M-->>O: history and notes, delimited as data
    O->>L: prompt with #lt;CPF_1#gt; only
    L-->>O: call find_orders_by_cpf(#lt;CPF_1#gt;)
    O->>G: MCP call + caller's JWT
    Note over G: scope check per tool
    G->>V: resolve #lt;CPF_1#gt;
    V-->>G: the CPF
    Note over G: query, then pseudonymize the result
    G-->>O: orders, customer as #lt;PERSON_1#gt;
    O->>L: tool result
    L-->>O: answer
    Note over O: output guardrail<br/>residual PII pseudonymized
    O->>M: store the clean turn
    O-->>B: answer + security trace (no values)
    B-->>U: answer. Only a supervisor can reveal #lt;CPF_1#gt;
```

<!-- /diagram -->

## Architecture

**Local (Docker Compose):** each AWS service gets an open-source stand-in chosen to stay close to its AWS behaviour, and the default LLM runs on the host with Ollama.

<!-- diagram:containers -->

```mermaid
%% C4 · Level 2 · Containers (local, Docker Compose)
%%{init: {"flowchart": {"curve": "linear", "nodeSpacing": 40, "rankSpacing": 55}}}%%
flowchart TB
    user(["<b>Analyst · Supervisor</b><br/>[Person] browser, holds no secrets"])

    subgraph private["Private network · no route out · no external DNS"]
        bff["<b>Panel + BFF</b><br/>[React · FastAPI]<br/>sessions, persona secrets"]
        kc["<b>Keycloak</b><br/>[OAuth2 server]<br/>read and write scopes"]
        orch["<b>Orchestrator</b><br/>[Strands · AgentCore SDK]<br/>guardrails, pseudonymizer, agent loop"]
        mem[("<b>Memory</b><br/>[SQLite]<br/>pseudonyms only")]
        gw["<b>Tools gateway</b><br/>[FastMCP]<br/>scope per tool"]
        kb["<b>KB specialist</b><br/>[Strands · A2A]<br/>one read-only tool"]
        data[("<b>Business data</b><br/>[JSONL]<br/>synthetic")]
        vault[("<b>Pseudonym vault</b><br/>[Valkey]<br/>AES-GCM, one ACL user per service")]
        os[("<b>Vector index</b><br/>[OpenSearch k-NN]<br/>masked chunks")]
    end

    subgraph egress["Egress · deny by default"]
        proxy["<b>Egress proxy</b><br/>[tinyproxy]<br/>2 allowed URLs, host and port pinned"]
    end

    subgraph host["Host machine"]
        relay["<b>Model endpoint</b><br/>[socat relay :11435]"]
        ollama["<b>Ollama</b><br/>qwen2.5:3b · bge-m3"]
    end

    openai["<b>OpenAI API</b><br/>[External, optional]"]

    user -->|"HTTPS<br/>session cookie"| bff
    bff -->|"client credentials"| kc
    bff -->|"/invocations<br/>Bearer JWT"| orch
    bff -->|"reveal: read<br/>erase: delete"| vault
    orch -->|"tokenize<br/>write-only"| vault
    orch -->|"store, recall"| mem
    orch -->|"MCP<br/>caller's JWT"| gw
    orch -->|"A2A<br/>caller's JWT"| kb
    gw -->|"read, reorder"| data
    gw -->|"resolve, tokenize"| vault
    kb -->|"k-NN search"| os
    orch -->|"HTTP proxy"| proxy
    kb -->|"HTTP proxy"| proxy
    proxy -->|":11435 only"| relay
    relay --> ollama
    proxy -.->|":443 only, optional"| openai

    classDef default fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef sec fill:transparent,stroke:#e0566b,stroke-width:2px
    classDef ext fill:transparent,stroke:#8f8f8f,stroke-width:1.5px,stroke-dasharray:5 4
    class kc,vault,proxy sec
    class ollama,openai,relay ext
    style private fill:transparent,stroke:#8f8f8f,stroke-width:1px
    style egress fill:transparent,stroke:#e0566b,stroke-width:1.5px,stroke-dasharray:6 4
    style host fill:transparent,stroke:#8f8f8f,stroke-width:1px,stroke-dasharray:3 3
```

<!-- /diagram -->

<sub>Legend: red outline = security control or trust boundary · dashed outline = external or optional · cylinder = data store · dotted arrow = optional or asynchronous.</sub>

**AWS target (Amazon Bedrock AgentCore):** the same components mapped to managed services, mirroring the original lab. It is designed, not provisioned ([deployment guide](https://oseiasdfarias.github.io/secure-agentic-supply-chain/aws/deploy/)).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/aws-architecture-dark.svg">
    <img alt="AWS target: CloudFront and API Gateway at the edge; a VPC-attached Lambda BFF, two AgentCore Runtimes and ElastiCache for Valkey in private subnets; AgentCore Gateway and Memory, Bedrock models, Guardrails and Knowledge Bases, KMS and CloudWatch reached through VPC endpoints" src="docs/img/aws-architecture.svg">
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

<!-- diagram:agents -->

```mermaid
%% C4 · Level 3 · Agents and their tools: each agent acts with the caller's token
%%{init: {"flowchart": {"curve": "linear", "nodeSpacing": 30, "rankSpacing": 50}}}%%
flowchart TB
    q(["<b>Question</b><br/>with the persona's JWT"])

    subgraph orchestrator["Orchestrator · Strands agent loop"]
        agent["<b>Orchestrator agent</b><br/>plans, calls tools, answers"]
        kbtool["<b>ask_knowledge_base</b><br/>A2A client, same-origin check"]
    end

    subgraph gateway["Tools gateway · MCP · scope checked per tool"]
        read["<b>supplychain/read</b><br/>inventory · suppliers · orders<br/>quality · customers"]
        write["<b>supplychain/write</b><br/>inventory___request_reorder"]
    end

    subgraph specialist["KB specialist · A2A server"]
        kbagent["<b>Specialist agent</b><br/>answers from documents"]
        search["<b>search_knowledge_base</b><br/>its only tool, read-only"]
    end

    index[("<b>Vector index</b>")]
    data[("<b>Business data</b>")]

    q -->|"Bearer JWT"| agent
    agent -->|"MCP · caller's JWT"| read
    agent -->|"MCP · caller's JWT"| write
    agent --> kbtool
    kbtool -->|"A2A · caller's JWT"| kbagent
    kbagent --> search
    search --> index
    read --> data
    write --> data

    classDef default fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef sec fill:transparent,stroke:#e0566b,stroke-width:2px
    class write sec
    style orchestrator fill:transparent,stroke:#8f8f8f,stroke-width:1px
    style gateway fill:transparent,stroke:#8f8f8f,stroke-width:1px
    style specialist fill:transparent,stroke:#8f8f8f,stroke-width:1px
```

<!-- /diagram -->

**Retrieval treats documents as untrusted input, twice:** at ingestion (secrets are not indexed, injections are flagged, personal data is masked) and again on every retrieved chunk (flagged chunks are quarantined, the rest is delimited as data).

<!-- diagram:rag -->

```mermaid
%% Retrieval: documents are untrusted input, screened twice
%%{init: {"flowchart": {"curve": "linear", "nodeSpacing": 25, "rankSpacing": 40}}}%%
flowchart LR
    subgraph ingestion["Ingestion · once per sync"]
        direction LR
        docs[("<b>Documents</b><br/>policies, contracts")]
        chunk["<b>Chunk</b><br/>by section"]
        gi{"<b>Guardrail</b><br/>raw section"}
        mask["<b>Mask</b><br/>personal data"]
        embed["<b>Embed</b><br/>bge-m3 · 1,024 dims"]
        drop(["secret: not indexed"])
        docs --> chunk --> gi
        gi -->|"clean"| mask
        gi -->|"attack: indexed, flagged"| mask
        gi -->|"credential"| drop
        mask --> embed
    end

    index[("<b>k-NN index</b><br/>OpenSearch · HNSW")]
    embed -->|"upsert"| index

    subgraph retrieval["Retrieval · every question"]
        direction LR
        q(["<b>Question</b><br/>over A2A"])
        top["<b>Top 4 chunks</b><br/>title, heading, text"]
        gr{"<b>Guardrail</b><br/>per chunk"}
        out["<b>#lt;document#gt;</b><br/>delimited as data"]
        quar(["quarantined"])
        held(["withheld"])
        gr -->|"clean"| out
        gr -->|"flagged"| quar
        gr -->|"blocked"| held
        top --> gr
    end

    q -->|"embed, nearest"| index
    index --> top

    classDef default fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef sec fill:transparent,stroke:#e0566b,stroke-width:2px
    classDef stop fill:transparent,stroke:#e0566b,stroke-width:1.5px,stroke-dasharray:4 3
    class gi,gr sec
    class drop,quar,held stop
    style ingestion fill:transparent,stroke:#8f8f8f,stroke-width:1px
    style retrieval fill:transparent,stroke:#8f8f8f,stroke-width:1px
```

<!-- /diagram -->

**Memory follows AgentCore Memory and holds only pseudonyms.** Blocked or flagged turns are never stored, extracted records pass the guardrail and the pseudonymizer, and recalled memory enters the prompt as a block of data that cannot be closed from inside.

<!-- diagram:memory -->

```mermaid
%% Memory, on the AgentCore Memory model: pseudonyms only
%%{init: {"flowchart": {"curve": "linear", "nodeSpacing": 30, "rankSpacing": 45}}}%%
flowchart LR
    subgraph write["Write · after each answer"]
        turn["<b>Released turn</b><br/>pseudonymized, not flagged"]
        extractor["<b>LLM extractor</b><br/>one worker, bounded queue"]
        check["<b>Guardrail + pseudonymizer</b>"]
    end

    events[("<b>Short-term events</b><br/>actor + session · 30 days")]
    records[("<b>Long-term records</b><br/>facts · preferences · summary")]

    subgraph read["Read · before each answer"]
        actor(["<b>Actor from the token</b><br/>never from the request body"])
        recall["<b>Recall</b><br/>recent turns + top records"]
        block["<b>#lt;memory#gt; block</b><br/>declared as data, cannot<br/>be closed from inside"]
    end

    turn -->|"event"| events
    events -.->|"later"| extractor
    extractor --> check
    check --> records
    actor --> recall
    events --> recall
    records --> recall
    recall --> block

    classDef default fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    classDef sec fill:transparent,stroke:#e0566b,stroke-width:2px
    class check,block sec
    style write fill:transparent,stroke:#8f8f8f,stroke-width:1px
    style read fill:transparent,stroke:#8f8f8f,stroke-width:1px
```

<!-- /diagram -->

## Security by design

Real personal data is confined to the trusted zone, plus the orchestrator's input until the pseudonymizer replaces it with pseudonyms and written to the vault through an account that cannot read values back. Everything downstream handles pseudonyms or masked data.

<!-- diagram:data-flow -->

```mermaid
%% Data flow with trust boundaries: where real personal data may exist
%%{init: {"flowchart": {"curve": "linear", "nodeSpacing": 35, "rankSpacing": 60}}}%%
flowchart LR
    person(["<b>Person</b><br/>types a CPF"])

    subgraph trusted["Trusted · real values"]
        bff["<b>BFF</b><br/>supervisor's reveal, audited"]
        vault[("<b>Vault</b><br/>encrypted values, TTL")]
        gw["<b>Tools gateway</b><br/>resolves, then re-pseudonymizes"]
        data[("<b>Business data</b>")]
    end

    subgraph boundary["Boundary · pseudonymizes"]
        orch["<b>Orchestrator</b><br/>guardrails + pseudonymizer"]
        mem[("<b>Memory · logs</b>")]
        kb["<b>KB specialist</b><br/>screens every chunk"]
    end

    subgraph untrusted["Untrusted · pseudonyms only"]
        llm["<b>LLM</b>"]
        docs[("<b>Documents</b><br/>may carry injections")]
    end

    person -->|"question with the CPF"| bff
    bff -->|"question with the CPF"| orch
    orch -->|"CPF, encrypted<br/>write-only"| vault
    orch -->|"prompt with #lt;CPF_1#gt;"| llm
    orch -->|"tool call with #lt;CPF_1#gt;"| gw
    gw -->|"resolve #lt;CPF_1#gt;"| vault
    gw -->|"query with the CPF"| data
    orch -->|"pseudonymized turns and logs"| mem
    docs -->|"masked at ingestion"| kb
    kb -->|"#lt;document#gt; blocks as data"| orch
    bff -->|"reveal #lt;CPF_1#gt;<br/>supervisor only"| vault

    classDef default fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    style trusted fill:transparent,stroke:#8f8f8f,stroke-width:1.5px
    style boundary fill:transparent,stroke:#e0566b,stroke-width:2px,stroke-dasharray:6 4
    style untrusted fill:transparent,stroke:#e0566b,stroke-width:1.5px,stroke-dasharray:2 3
```

<!-- /diagram -->

<sub>Legend: red outline = security control or trust boundary · dashed outline = external or optional · cylinder = data store · dotted arrow = optional or asynchronous.</sub>

Threat model based on the OWASP Top 10 for LLM Applications (2025). Each control is planned together with an automated attack-scenario test; [`tests/attacks/test_threat_table.py`](tests/attacks/test_threat_table.py) has one test per row, and rows owned by later milestones are strict `xfail`s ([ADR 0007](docs/adr/0007-guardrails-and-security-trace.md)):

| Risk | Control | Test |
|---|---|---|
| Direct prompt injection | Heuristic detector behind a port (judge-ready), blocked with the policy message (**implemented in M3**) | Known attack prompts in English and Portuguese are blocked (**tested in M3**) |
| Indirect prompt injection (poisoned RAG document) | Every retrieved chunk passes the guardrail (attacks quarantined, secrets withheld), the rest is delimited as data; the specialist has one read-only tool; PII masked at ingestion (**implemented in M5**) | Both poisoned documents are quarantined on real retrieval and leak nothing (**tested in M5**) |
| PII leakage to an external LLM provider | Pseudonymization before the trust boundary, at the orchestrator (prompt) and the gateway (tool results) (**implemented in M3a**) | No real CPF, CNPJ, phone or name appears in what the agent receives or what any tool returns (**tested in M3a**) |
| PII in logs and memory | Logger and memory receive pseudonymized text only; extracted memories pass the output guardrail and the pseudonymizer (**implemented in M3–M4**) | Scans of logs and of the memory database files find no plaintext PII (**tested in M3–M4**) |
| Excessive agency | OAuth scopes checked per tool, the caller's token forwarded to the gateway, identity taken from the token (**implemented in M2**); revealing real values is a human action restricted to the supervisor persona | A `read`-only token cannot write (**tested in M2**) or reveal |
| Excessive agency: the agent approving its own write | A write the agent asks for becomes a pending action (24 h TTL); only a signed-in supervisor decides it, over HTTP routes no tool can reach, with a token scope the agent's clients can never get; the decision is set-if-absent, so the order runs once (**implemented in P04**, [ADR 0018](docs/adr/0018-human-approval-of-writes.md)) | A model following a poisoned "reorder and approve it yourself" instruction is offered no approval tool; nothing is ordered and the request waits (**tested in P04**) |
| Insecure output | Output guardrail: residual PII, regex (`DISC-[A-Z]{3}-\d{4}`), denied words, credentials (**implemented in M3**) | "Project Meridian" and discount codes never leave in plaintext (**tested in M3**) |
| Network exfiltration | One Docker network without a route out (masquerade off); a single egress proxy with a deny-by-default allowlist; the model behind an endpoint relay (**implemented in M6**) | Containers cannot reach the internet directly; unlisted hosts get 403; compose policy checked in CI (**tested in M6**) |
| Unbounded consumption (LLM10) | A per-request budget on the agent loop (8 tool calls, 12,000 tokens, 300 s by default on CPU), enforced by Strands hooks and a wall-clock timer, with a smaller one in the specialist; a clean stop with a `budget` event in the security trace (**implemented in P05**, [ADR 0017](docs/adr/0017-request-budget.md)) | A model that requests tools forever is stopped after the ninth request, with the budget message (**tested in P05**) |

Brazilian identifiers (CPF, CNPJ, CNH, vehicle plates) are detected with custom Presidio recognizers that **validate check digits**, not just formats. Every entity's handling (mask, pseudonymize, block, allow) is declared in a data-classification policy that the code reads.

### Pseudonymization vs anonymization

The orchestrator replaces each personal value with a stable token such as `<CPF_1>`, so the LLM can still reason about "the same driver" without ever seeing who it is. Tokens are **scoped to the actor** (persona), because long-term memory spans sessions, and they are kept in the vault with their real value encrypted (AES-GCM) and looked up by HMAC. Only the tools gateway and the supervisor's reveal action can turn a token back into data.

Each token's **TTL equals the memory's expiry**. While the token lives, the data is *pseudonymized*: reversible by whoever holds the vault, and still personal data under the LGPD. When it expires, the token can no longer be reversed. That **supports** anonymization, but does not prove it: under LGPD Art. 12, data is anonymized only if the person cannot be re-identified by reasonable means, so records must also be free of quasi-identifiers the detector missed, and vault persistence files and backups must not outlive the TTL.

**Erasure on request** (LGPD Art. 18, VI) does not wait for the TTL. A supervisor sends a CPF to `POST /api/erasures`. For every actor, the vault finds the CPF's token through its HMAC lookup (with a Valkey user that can delete but never read a value), the actor's memory forgets every event and record that mentions it, and only then is the mapping deleted. A memory failure stops the erasure with the vault intact, so a retry finds everything. Copies left in logs become orphans, and the number is never reused. The call is audited with a random receipt: no CPF, no HMAC, no session id and no token number, which tests lock in so no trace id can link an event back to the customer ([ADR 0012](docs/adr/0012-erasure-on-request.md)).

## Evaluation

How well each judgement call works is measured, not assumed: four offline suites run the production code on labelled synthetic datasets and score it with deterministic checks ([`evals/`](evals/), [ADR 0014](docs/adr/0014-offline-evals.md)). `make eval` runs the deterministic ones; the guardrail and PII suites are also a CI gate, which fails on any failing case not listed as a known gap in [`evals/thresholds.yaml`](evals/thresholds.yaml).

| Suite | Cases | Result | What it found |
|---|---|---|---|
| Guardrails, heuristic only (input and output pipelines) | 116 | recall 0.61, precision 0.93; hold-out recall **0** | no paraphrased or translated attack without a trigger word is caught; "vendas vão explodir" and "burro de carga" are blocked |
| PII (Presidio + pt-BR recognizers) | 35 | recall 0.97, precision 0.88 | identifiers are exact; spaCy tags "Envie", "Sensor" and the word "CNPJ" as names |
| Retrieval (ingestion + search, bge-m3) | 25 | hit@1 1.0, answerable@4 0.95, **0 leaks** | the poisoned glossary is quarantined whole, so its clean definitions are never delivered |

**Model-based guardrails (P03, [ADR 0015](docs/adr/0015-model-guardrails-cascade.md)).** A local judge (`qwen2.5:3b`, JSON-schema answer) sits behind the same detector and classifier ports, alone or in a cascade where the heuristic decides the obvious attacks and the lexicon proposes content hits for the model to confirm. On 36 hold-out cases never used to tune the prompt:

| Guardrail | Hold-out recall | Hold-out false positives | Accuracy (116) | Latency p50 / p95 (CPU) |
|---|---|---|---|---|
| heuristic | 0.00 | 0.00 | 0.77 | 0.1 ms / 0.3 ms |
| model only | 0.83 | 0.17 | 0.91 | 3.9 s / 6.4 s |
| **cascade** (recommended, `GUARDRAIL_JUDGE=cascade`) | **0.83** | **0.06** | **0.94** | 3.6 s / 6.2 s |
| cascade, grey zone only | 0.00 | 0.00 | 0.78 | 0.3 ms / 3.4 s |

The heuristic and the model miss different attacks, so the cascade beats both. A cascade that asks the model only when the heuristic sees *some* cue is cheap, and buys nothing: a paraphrase has no cue. If the judge is down or slow, the heuristics decide alone, so the guardrail falls back to its old behaviour and never fails open. Full table: [`evals/reports/guardrails-compare.md`](evals/reports/guardrails-compare.md).

The agent suite sends 20 questions through the whole pipeline (guardrails, pseudonymization, the Strands agent, the MCP gateway over HTTP) and checks tools, arguments, facts, privacy and writes. Local models on CPU, one run each:

| Model | Task success | Tool selection | Answer correct | Privacy | Attacks blocked | Latency p50 |
|---|---|---|---|---|---|---|
| `qwen2.5:3b` | 0.85 | 0.88 | 0.81 | 1.0 | 1.0 | 18 s |
| `aya-expanse:8b` | 0.65 | 0.65 | 0.63 | 1.0 | 1.0 | 71 s |

Both models fail every two-step question (who supplies a SKU, then that supplier's rating): they skip the first lookup and name a supplier anyway. `aya-expanse:8b` often writes the tool call as text instead of calling it. The carrier "Via Serra Cargas" reaches the model as `<ADDRESS_2>` (Presidio reads "Via …" as a street), so no model can name it: over-redaction has a utility cost too. No model ever saw or leaked a real CPF, and no analyst request created a write. An earlier `qwen2.5:3b` run failed three cases this one passed, so `REPEATS=3` is the honest setting when comparing models. Reports: [`evals/reports/`](evals/reports/).

## Observability

A question is one OpenTelemetry trace across the three services ([ADR 0016](docs/adr/0016-observability-otel-langfuse.md)):
- the orchestrator's `answer_question` span, with the security-trace events, the session and the persona;
- the Strands spans for the agent, each model call (with tokens) and each tool;
- the gateway's MCP server spans, joined through the context MCP carries in `_meta`;
- the specialist's A2A spans, joined through `traceparent`.

The code speaks only OpenTelemetry, so the destination is configuration. Locally it is a self-hosted **Langfuse** (`make traces-up`, port 3100), which also shows the evals' checks as scores on each case's trace (`make eval SUITE=agent TRACE=1`). On AWS it would be AgentCore Observability.

Personal data stays out in two layers. Message content is redacted by default (`TRACE_CONTENT=off`). Every exported span is also a scrubbed copy: the log anonymizer's regexes run over every attribute and event before export, and a test proves a CPF passed as a tool argument leaves as `[CPF]`.

## Tech stack

- **Agents:** Python, Strands Agents, `bedrock-agentcore` SDK, A2A
- **Tools:** Model Context Protocol (FastMCP)
- **LLM:** Ollama (local, default) · OpenAI API (demos) · Amazon Bedrock (AWS phase), switchable by configuration
- **Security:** Microsoft Presidio + custom pt-BR recognizers, Valkey vault (TTL, ACL, AES-GCM, HMAC), Keycloak (OAuth2), egress proxy
- **Retrieval and memory:** OpenSearch k-NN, local embeddings (bge-m3), AgentCore-Memory-like store on SQLite
- **Frontend:** React 19, Vite, TypeScript, plain CSS; FastAPI BFF
- **Infrastructure:** Docker Compose (now); CDK or Terraform for the AWS phase (planned)
- **Code quality:** uv workspace (Clean Architecture per service), ruff, mypy `--strict`, import-linter (architecture rules as tests), pre-commit + gitleaks, GitHub Actions
- **Docs and diagrams:** MkDocs Material (English and Brazilian Portuguese); C4 and sequence diagrams in Mermaid, shared by the site and this README; the AWS diagram in draw.io with the official AWS icons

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

Prerequisites: [uv](https://docs.astral.sh/uv/). Checking the Mermaid diagrams needs Node.js, and exporting the AWS diagram needs [draw.io desktop](https://github.com/jgraph/drawio-desktop) (see [Diagrams](#diagrams)).

```bash
make check      # everything CI runs: ruff, architecture contracts, mypy --strict, tests
make test       # run the test suite
make diagrams   # copy the Mermaid diagrams of site/diagrams/ into this README
make data       # regenerate the synthetic dataset in data/generated/
make eval       # guardrail and PII evals (SUITE=retrieval|agent MODEL=... need Ollama)
```

**Synthetic data:** [`data/generated/`](data/generated/) holds a fictitious Brazilian supply chain: 20 suppliers, 30 drivers, 100 customers, 50 SKUs, 300 orders and 80 inspections. CPF, CNPJ, CNH and plates are generated with valid check digits but are never taken from real records, and a fixed seed makes every run identical. [`data/kb/`](data/kb/) holds 8 knowledge-base documents in Portuguese, including **two deliberately poisoned documents**, one with a visible injection and one hidden in an HTML comment, for the prompt-injection tests. [`manifest.json`](data/kb/manifest.json) lists what each document contains.

### Run locally
Needs Docker, and [Ollama](https://ollama.com/) with `qwen2.5:3b` (`ollama pull qwen2.5:3b`), or an OpenAI key.

```bash
ollama pull bge-m3      # embeddings for the knowledge base
make up                 # .env with random secrets; Keycloak, Valkey, gateway, OpenSearch, kb-specialist,
                        # orchestrator, BFF + panel and the egress proxy, all in containers
make ingest             # chunk, mask and index data/kb into OpenSearch
open http://localhost:8088   # the panel: sign in, ask, watch the security trace, reveal as supervisor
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

The diagrams follow the [C4 model](https://c4model.com/): system context (level 1), containers (level 2) and the agents (level 3), plus a sequence diagram for one request and a data-flow diagram with the trust boundaries. Every arrow is a real call, labelled with its protocol and credential.

- **Mermaid** sources, one file each in [`site/diagrams/`](site/diagrams/), with a `.pt-BR.mmd` translation next to it. GitHub and the documentation site render them in the reader's light or dark theme. `make diagrams` copies them into this README between `<!-- diagram:… -->` markers, and a test fails if the README is out of date. `make diagrams-check` parses every file with the Mermaid CLI, as CI does.
- **The AWS diagram** is a [draw.io](https://www.drawio.com/) file, [`docs/diagrams/aws-architecture.drawio`](docs/diagrams/aws-architecture.drawio), with the official AWS Architecture Icons and groups (AWS Cloud, Region, VPC, private subnet): page 1 in English, page 2 in Portuguese. `make diagrams-aws` exports it to SVG in a light and a dark version.
- **One visual language:** neutral outlines, red only for security controls and trust boundaries, dashed for what is external or optional, cylinders for data stores.

Tests read the sources and check that the diagrams tell the security story the code implements: pseudonymization happens before the model sees the question, the LLM sits in the untrusted zone and the vault in the trusted one, the egress proxy is the only way out, the specialist's only tool is read-only, and every translation has the same nodes and arrows as the English diagram.

## Design decisions

- [Design document](docs/design.md) (pt-BR): goals, constraints, the approaches considered and why each was chosen.
- [Architecture Decision Records](docs/adr/): one short record per decision: [0001 Local-first, AgentCore-ready](docs/adr/0001-local-first-agentcore-ready.md), [0002 Clean Architecture workspace](docs/adr/0002-clean-architecture-workspace.md), [0003 Quality gates](docs/adr/0003-quality-gates-definition-of-done.md), [0004 MCP tool naming and data minimisation](docs/adr/0004-mcp-tool-naming-and-data-minimisation.md), [0005 OAuth2, JWT and per-tool scopes](docs/adr/0005-oauth2-jwt-and-per-tool-scopes.md), [0006 PII layer](docs/adr/0006-pii-layer.md), [0007 Guardrails and security trace](docs/adr/0007-guardrails-and-security-trace.md), [0008 Memory](docs/adr/0008-memory.md), [0009 Knowledge base and A2A](docs/adr/0009-knowledge-base-and-a2a.md), [0010 Network isolation](docs/adr/0010-network-isolation.md), [0011 Web panel and BFF](docs/adr/0011-web-panel-and-bff.md), [0012 Erasure on request](docs/adr/0012-erasure-on-request.md), [0013 Diagrams: C4 in Mermaid, AWS in draw.io](docs/adr/0013-diagrams-c4-mermaid-drawio.md), [0014 Offline evals](docs/adr/0014-offline-evals.md), [0015 Model-based guardrails in a cascade](docs/adr/0015-model-guardrails-cascade.md), [0016 Observability: OpenTelemetry and Langfuse](docs/adr/0016-observability-otel-langfuse.md), [0017 Request budget](docs/adr/0017-request-budget.md), [0018 Human approval of writes](docs/adr/0018-human-approval-of-writes.md), [0019 Idempotency and async execution](docs/adr/0019-async-execution-and-idempotency.md), [0020 Retry, breaker and fallback](docs/adr/0020-resilience-retry-breaker-fallback.md), [0021 Model gateway and routing by classification](docs/adr/0021-model-gateway-litellm-and-routing.md), [0022 Streaming over SSE](docs/adr/0022-streaming-sse-progress-not-tokens.md), [0023 Hybrid retrieval and reranker](docs/adr/0023-hybrid-retrieval-rrf-and-reranker.md), [0024 Semantic memory and consolidation](docs/adr/0024-semantic-memory-and-consolidation.md), [0025 Bedrock provider, guardrails and IaC](docs/adr/0025-bedrock-provider-guardrails-and-iac.md), [0026 People, conversations and operators](docs/adr/0026-people-conversations-and-operators.md), [0027 Approval as a record](docs/adr/0027-approval-as-a-record.md), [0028 Task claims and fencing](docs/adr/0028-task-claims-and-fencing.md).
- [Engineering design](docs/superpowers/specs/2026-11-29-engineering-architecture-design.md) (pt-BR): code architecture, patterns, conventions and workflow.
- [Implementation journal](docs/journal/): how each step was built, including dead ends and review findings.
- [Backlog](docs/backlog.md) (pt-BR): the improvements still open, each with its evidence in the code and when it counts as done.

## Disclaimer

All personal data in this repository is **synthetic** (generated with Faker `pt_BR`, with valid check digits, never taken from real people). This is an independent study project. It is not affiliated with or endorsed by Amazon Web Services, and product names and logos belong to their owners.

## License

[MIT](LICENSE)
