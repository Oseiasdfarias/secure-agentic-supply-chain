---
hide:

  - navigation
---

# Agentic AI techniques

An *agent* here is a language model in a loop: it reads the conversation, decides whether to call a tool, reads the result, and repeats until it can answer. This page describes the techniques the system combines, and how each one is made safe.

## Orchestrator and specialist (multi-agent)

The system has two agents with different jobs:

- **Orchestrator:** the agent the user talks to. It owns the conversation, the business tools and the security layers.
- **Knowledge-base specialist:** answers questions about company documents, with exactly one read-only tool.

{{diagram:agents}}

The orchestrator sees the specialist as just another tool, `ask_knowledge_base`. This **orchestrator–specialist** pattern keeps each agent's context and permissions small. The specialist never sees orders or customers, and the orchestrator never sees raw documents.

## Tool use over MCP

Business capabilities are exposed by an **MCP (Model Context Protocol)** server: list inventory, find suppliers, read quality inspections, list orders, request a reorder. MCP gives the model a typed catalogue of tools (name, description, JSON schema of arguments) and a standard way to call them over HTTP.

- **Tool names and descriptions are part of the prompt.** They are written so that the model picks the right tool from a short question, and their argument schemas are strict.
- **The tools return the minimum.** A tool returns the fields a question needs, not whole records (data minimisation).
- **Permissions are per tool.** Read tools need `supplychain/read`, and the reorder tool needs `supplychain/write`. The gateway checks this against the **caller's** token, which the agent forwards, so the model cannot escalate by "deciding" to call a write tool.

## Agent-to-agent delegation (A2A)

The specialist runs as an **A2A** server, the open Agent2Agent protocol: it publishes an *agent card* (who it is, what skills it offers) and accepts tasks as JSON-RPC messages. The orchestrator's client:

- checks that the agent card points to the configured address, so a wrong or hostile card can't redirect the caller's token;
- sends the question with the caller's bearer token, which the specialist verifies like any other service;
- treats a failed task as "knowledge base unavailable", never as an answer;
- receives the specialist's reply inside a `<kb_answer>` element that its prompt calls data.

## Retrieval-augmented generation (RAG)

Company documents (policies, procedures, contracts) are turned into a searchable knowledge base:

{{diagram:rag}}

1. **Chunking:** documents are split by section, and long sections by paragraph, up to about 1,200 characters, so each chunk carries one idea with its heading and title.
2. **Screening at ingestion:** each whole section passes the guardrail on its raw text.
    - A section with credentials or a denied term is **not indexed at all**.
    - A section that looks like a prompt injection is indexed with every chunk **flagged**, so a payload split across chunks is still caught.
3. **Masking:** personal data in titles, headings and text is masked (`<CPF>`, `<PERSON>`) before anything is stored. The knowledge base answers questions about procedures and has no reason to hold anyone's CPF.
4. **Embeddings:** each chunk becomes a 1,024-dimension vector (bge-m3 locally, multilingual; Titan Text Embeddings V2 on AWS).
5. **Hybrid search:** the question is embedded the same way and matched two ways: k-NN over the vectors (HNSW, inner product on normalised vectors, the lab's index) and BM25 over the same title, heading and text. Twenty candidates from each are fused by Reciprocal Rank Fusion (k = 60). A reranker can reorder them behind the guardrail; it is off by default ([Retrieval](decisions/retrieval.md)).
6. **Untrusted retrieval:** every retrieved chunk (title, heading and text) passes the guardrail again before the specialist's model reads it.
    - Flagged chunks are quarantined.
    - Sensitive chunks are withheld.
    - The rest are delimited as `<document>` data. The delimiter is neutralised inside the text, so a chunk cannot close it or forge another one.

## Memory

Memory follows the model of **Amazon Bedrock AgentCore Memory**:

- **Short-term memory** is a list of events (user and assistant turns) per *actor* and *session*. They come back as the conversation history of the next question in the same session.
- **Long-term memory** is a set of records extracted *asynchronously* by three strategies, each in its own namespace:
    - **semantic:** facts about the user's work;
    - **user preference:** "prefers detailed reports in tables";
    - **summary:** a summary of each session.

    A language model extracts them in a constrained format after a short delay, so the extraction never slows the answer down.

{{diagram:memory}}

Memory is a classic path for **memory poisoning**: whatever is stored is replayed into future prompts. So:

- only released, pseudonymized text is stored;
- a turn blocked on input or output is never stored, and neither is a reply the guardrail flagged;
- extracted records pass the output guardrail and the pseudonymizer before they are saved;
- recalled records enter the prompt inside a `<memory>` block that is declared as data and cannot be closed from inside;
- memory is keyed by the identity in the token and the signed-in person, so two personas sending the same session id see different memories.

## Guardrails as a pipeline

The guardrail is a **chain of responsibility**: an ordered list of steps that each inspect the text and may block it, mask part of it, or flag it. The steps cover denied words, prompt attacks, credentials, custom regexes and content filters. Their configuration uses the same field names as an Amazon Bedrock `CreateGuardrail` request, and each step adds a trace event.

The prompt-attack and content steps sit behind interfaces. Heuristics decide first; a small judge model (or, on AWS, Bedrock Guardrails) decides what they leave open, in a cascade. Recall went from 0.61 to 0.95 on all 116 cases, and from 0 to 0.83 on the hold-out ([Guardrails](decisions/guardrails.md)).

## Model-agnostic agents

The agents are written with **Strands Agents**, which talks to many model providers through one interface. A factory picks the model from configuration:

- a local model with Ollama (`qwen2.5:3b`), the default, so that no data leaves the machine;
- OpenAI for demos, through the egress proxy and with synthetic data only;
- Amazon Bedrock on AWS.

The security layers sit around the agent, not inside the model, so they behave the same with any of them.

## Human in the loop

Revealing a real value is deliberately **not** a tool. A model never decides to de-pseudonymize anything. It is a button in the panel, enabled only for the supervisor persona, checked again on the server (the persona's token must carry `supplychain/write`, and the token must belong to the same actor), rate-limited and audited.
