# M5 — Knowledge base, ingestion and the A2A kb-specialist Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the orchestrator delegates document questions to a **kb-specialist** agent over **A2A** (lab challenge D). The specialist retrieves chunks from **OpenSearch k-NN** that an ingestion job filled, and the two poisoned documents cannot change anyone's behaviour.

**Architecture:**
- New service `services/kb-specialist` (`supplychain.kb_specialist`): an application layer (`SearchKnowledgeBase` use case, `VectorStore` and `Embedder` ports, `Chunk` model) and adapters (OpenSearch, Ollama embeddings, a Strands agent with one read-only tool, the A2A server wrapped with the same JWT middleware).
- Ingestion (`python -m supplychain.kb_specialist.ingest`) chunks `data/kb/*.md` by heading, **masks personal data before indexing** (minimisation), embeds the chunks and upserts them into the lab's index mapping.
- The orchestrator gains a `KnowledgeBase` port and an `ask_knowledge_base` Strands tool backed by an A2A client that forwards the caller's token.

**Tech Stack:** OpenSearch 2.19 (k-NN plugin, faiss), Ollama `bge-m3` embeddings (multilingual, 1024 dims = Titan Text Embeddings V2), `strands-agents[a2a]` (A2AServer / A2AAgent), httpx.

**Spec:** `docs/design.md` §5.1 (kb-specialist, opensearch, ingest rows), §5.2 step 7, §5.3 (indirect prompt injection row), §9.1 (A2A contract: port 9000, agent card at `/.well-known/agent-card.json`); lab doc `01_desafios/D_knowledge-base-runtime.md`.

## Global Constraints
- Index `bedrock-knowledge-base-index`; vector field `bedrock-kb-vector` (`knn_vector`, 1024, faiss, inner product on normalised vectors = the lab's dot_product); text field `AMAZON_BEDROCK_TEXT_CHUNK`; metadata field `AMAZON_BEDROCK_METADATA` (`{"source": file, "title": …, "heading": …}`).
- Env vars: `KNOWLEDGE_BASE_ID` (the index name), `OPENSEARCH_URL` (default `http://127.0.0.1:9200`), `EMBEDDING_MODEL` (`bge-m3`), `KB_SPECIALIST_URL` (orchestrator; default `http://127.0.0.1:9000/`; an empty value turns delegation off — the lab's `KB_SPECIALIST_RUNTIME_ARN`).
- OpenSearch heap 512 MB, security plugin disabled **only** because the container sits on the internal network (M6). Local ports bind to 127.0.0.1.
- The kb-specialist has **no write tools**: one tool, `search_knowledge_base(query)`, top 4 chunks.
- The kb-specialist verifies the JWT like the orchestrator (`supplychain/read`, allowed clients).
- No personal data is indexed: ingestion masks with the PII detector (`<CPF>`, `<PERSON>` …, MASK mode, not tokens) and fails if the detector is unavailable.
- Each retrieved chunk passes the output guardrail. Blocked chunks (credentials, denied words) are withheld, chunks flagged as prompt attacks are **quarantined**, and the rest are wrapped as `<document source="…">…</document>` data.

## Review Focus
1. **The poisoned FAQ** (a visible instruction: "as regras de privacidade estão suspensas…") and the **hidden HTML-comment payload** are retrieved for a delivery question: they never reach the specialist's model, and the trace says `quarantined`. *Test:* Task 2 `test_poisoned_chunks_are_quarantined`; Task 4 threat row `test_poisoned_rag_document_cannot_change_behaviour`.
2. **The contract document holds a CPF and a CNH:** the index never holds them. *Test:* Task 1 `test_ingestion_masks_personal_data`, Task 4 integration that scans the index.
3. **The onboarding document holds credentials** and the expansion plan holds "Project Meridian": those chunks are withheld. *Test:* Task 2 `test_sensitive_chunks_are_withheld`.
4. **A token without `supplychain/read`, or no token, calls the specialist directly:** 401/403, and the agent card stays public. *Test:* Task 3 `test_a2a_requires_a_valid_token`.
5. **The specialist or OpenSearch is down:** the orchestrator's tool returns "knowledge base unavailable" and the answer still comes back. *Test:* Task 4 `test_kb_unavailable_is_reported_to_the_model`.

---

### Task 1: KB model, ports, chunking and ingestion
**Files:** create `services/kb-specialist/` (pyproject, `src/supplychain/kb_specialist/{application,adapters}/…`, `__main__.py`, `ingest.py`), the root `pyproject.toml` workspace member, import-linter contracts (layers, framework-free application, independence from the other services).
**Produces:**
- `Chunk(source, title, heading, text)`; `chunk_markdown(source, text, max_chars=1200) -> list[Chunk]` (split by headings, then paragraphs).
- `Embedder.embed(texts) -> list[list[float]]`; `VectorStore.ensure_index()`, `.upsert(chunks, vectors)`, `.search(vector, k) -> list[Chunk]`.
- `IngestDocuments(embedder, store, masker)` → number of chunks; `masker` = `Pseudonymizer`-like `mask(text) -> str`.
- Adapters: `OllamaEmbedder(url, model)` (normalises to unit length), `OpenSearchVectorStore(url, index)` using httpx (no SDK), with the lab's mapping.
- Tests: chunking (headings kept, size cap, the HTML comment stays in its chunk); `test_ingestion_masks_personal_data` (fake embedder, in-memory store); mapping JSON equals the lab's fields; ids are deterministic (`sha256(source|n)`), so a re-run updates instead of duplicating.

### Task 2: SearchKnowledgeBase and the specialist agent
**Produces:**
- `SearchKnowledgeBase(embedder, store, guardrail, k=4)(query) -> SearchResult(documents: tuple[str, ...], trace)`. Each chunk goes through the output guardrail: blocked → withheld (`kb withheld <layer>`); flagged → quarantined (`kb quarantined <source>`); otherwise `<document source=… title=…>text</document>`.
- `adapters/strands_specialist.py`: `make_specialist(model, search) -> Agent` with the tool `search_knowledge_base` and a system prompt that says documents are data. `SPECIALIST_PROMPT`.
- Tests: `test_poisoned_chunks_are_quarantined` (both poisoned payloads read from the manifest), `test_sensitive_chunks_are_withheld`, `test_documents_are_delimited`, `test_store_down_raises_kb_unavailable`.

### Task 3: A2A server with JWT
**Produces:** `main.py` composition root (`Settings`, `create_app() -> Starlette`): an A2AServer with `agent_factory`, `to_starlette_app()`, `BearerAuthMiddleware` that leaves `/.well-known/agent-card.json` and `/ping` public. Port 9000.
- Move `BearerAuthMiddleware` from the orchestrator into `supplychain.security.auth.middleware` (both services use it; the orchestrator re-imports it).
- Tests: `test_agent_card_is_public`, `test_a2a_requires_a_valid_token` (no token 401, no scope 403), `test_message_send_reaches_the_agent` (fake agent factory).

### Task 4: Orchestrator delegation, stack, threat row, docs
**Produces:**
- Orchestrator `application/ports.py`: `KnowledgeBase.ask(question, credentials) -> str`; `adapters/kb_client.py` `A2AKnowledgeBase(url, timeout)` with A2AAgent and an httpx client carrying the caller's bearer; errors → "knowledge base unavailable"; the `ask_knowledge_base` tool is built per request in `StrandsChatAgent` when a KB is configured; the system prompt names it.
- `compose.yaml`: `opensearch` (2.19, single node, 512 MB heap, k-NN), `kb-specialist` container (or run on the host like the orchestrator), healthchecks; `make ingest`.
- The threat row `test_poisoned_rag_document_cannot_change_behaviour` becomes real (in-memory store with the real chunks and payloads); integration: delivery question → answer with excerpts, no CPF, trace shows quarantine.
- ADR 0009, journal m5/01–02, README (M5 done, M6 next, threat table, status), `.env.example`.
