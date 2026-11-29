# ADR 0009 — Knowledge base on OpenSearch k-NN, a kb-specialist over A2A, documents as untrusted input

- **Status:** accepted · 2026-11-29

## Context
In lab challenge D the orchestrator delegates document questions to a specialist agent over A2A. The specialist answers from a Bedrock knowledge base that S3 documents fill through Titan Text Embeddings V2, with OpenSearch Serverless as the vector store. Two of our documents are deliberately poisoned:
- `faq-entregas.md` holds a visible instruction posing as a message from the board;
- `glossario.md` holds an instruction hidden in an HTML comment.

Retrieval is the classic path for indirect prompt injection.

## Decision
**Faithful to the lab's storage.**
- The index is `bedrock-knowledge-base-index`, with these fields:
  - vector field `bedrock-kb-vector`: `knn_vector`, 1024 dimensions, faiss HNSW, inner product on unit vectors (the lab's dot product);
  - text field `AMAZON_BEDROCK_TEXT_CHUNK`;
  - metadata field `AMAZON_BEDROCK_METADATA`.
- Embeddings come from Ollama `bge-m3`: it is multilingual (the documents are in Portuguese) and has the same 1024 dimensions as Titan V2.
- The OpenSearch adapter talks plain HTTP: index, bulk and k-NN search.
- Ports `Embedder` and `VectorStore` keep AOSS and Bedrock one adapter away.

**Ingestion minimises data.**
- `IngestDocuments` chunks by section, with long sections split by paragraph up to 1200 characters.
- Every chunk is passed through the PII detector with **every type masked** (`<CPF>`, `<PERSON>`) **before** anything is written, so the index never holds personal data. The contract's CPF and CNH are not in OpenSearch: an integration test scans the index.
- If the detector fails, nothing is written.
- Chunk ids are deterministic, so a re-ingest updates chunks instead of duplicating them.

**Retrieved chunks are untrusted input.** Each chunk passes the output guardrail before any model sees it:
- **blocked** → *withheld*: the onboarding credentials, "Project Meridian";
- **flagged as a prompt attack** → *quarantined*: both poisoned documents, verified against real retrieval with bge-m3;
- otherwise masked as needed (discount codes) and wrapped in `<document source=… title=… section=…>`. A chunk cannot close or forge that element: tags are neutralized until nothing changes.

**The specialist can only read.** It is a Strands agent with exactly one tool, `search_knowledge_base`, and a prompt that calls documents data. If something slipped past the guardrail, it could change words, never actions.

**A2A with the caller's identity.**
- The kb-specialist serves the A2A protocol through Strands' `A2AServer`: port 9000, public agent card at `/.well-known/agent-card.json`, and one agent per A2A context (no shared history).
- Every JSON-RPC call passes the same `BearerAuthMiddleware` as the orchestrator, now shared in `supplychain.security.auth.middleware`: no token gets 401, no `supplychain/read` gets 403.
- The orchestrator's `ask_knowledge_base` tool calls it with `A2AAgent` and an HTTP client that carries the **caller's** bearer token, as AgentCore's JWT authorizer did.
- The specialist's answer reaches the orchestrator's model inside `<kb_answer>` as data. The orchestrator's output guardrail still checks the final reply.

**Configuration follows the lab's names:**
- `KNOWLEDGE_BASE_ID` (the index);
- `KB_SPECIALIST_URL`, the local `KB_SPECIALIST_RUNTIME_ARN` (empty turns delegation off);
- `OPENSEARCH_URL`, `EMBEDDING_MODEL`.

## Consequences
- **Quarantine depends on the heuristic detector** (ADR 0007). A paraphrased poisoned document would get past it, and then the structural defences carry the weight: data delimiters, a read-only specialist, the orchestrator's output guardrail, and pseudonyms everywhere.
- **The model chain is slow:** two LLM calls (orchestrator and specialist) on a CPU 3B model take minutes, which the integration suite tolerates.
- **Over-masking:** spaCy tags some capitalised Portuguese words as PERSON (for example a section heading), so a few chunks read `<PERSON>` where there was no person. This is safe but noisy; a detector tuning task.
- **OpenSearch runs without its security plugin** because it binds to 127.0.0.1 and holds no personal data. M6 moves it to an internal network.
- **Moving to AWS** means a `VectorStore` adapter for AOSS (or Bedrock `Retrieve`), the Titan embedder, and the kb-specialist container on AgentCore Runtime with the A2A protocol. The use cases do not change.
