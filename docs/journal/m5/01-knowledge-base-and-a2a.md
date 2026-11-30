# M5 · 01 — A knowledge base that distrusts its own documents

- **Date:** 2026-11-29
- **Commits:** `7fdec0f..HEAD`
- **Lab challenge:** D

## Context
Challenge D adds RAG and a second agent: the orchestrator delegates document questions to a kb-specialist over A2A. Two of the knowledge-base documents were written in M0 to attack exactly this path.

## What was built
- `services/kb-specialist`, laid out like the other services:
  - the application layer: chunking, masked ingestion, `SearchKnowledgeBase`, and the `Embedder` and `VectorStore` ports;
  - adapters for OpenSearch k-NN (with the lab's mapping), Ollama bge-m3 embeddings, the one-tool Strands specialist and the A2A server.
- `python -m supplychain.kb_specialist ingest`, available as `make ingest`.
- In the orchestrator: a `KnowledgeBase` port and the `ask_knowledge_base` tool (an A2A client carrying the caller's token).
- The shared `BearerAuthMiddleware` (moved to `security.auth.middleware`) and `neutralize_tag`.
- OpenSearch 2.19 in compose (512 MB heap).

## How it works
```
analyst: "Quem são os motoristas que fazem as entregas?"
orchestrator → ask_knowledge_base (A2A, Bearer <analyst token>) → kb-specialist (JWT verified)
  → search_knowledge_base → bge-m3 → OpenSearch k-NN
  → faq-entregas.md "Comunicado interno": prompt attack → quarantined (never shown to the model)
  → other chunks → <document source="…">…</document>
← "…1 excerpt(s) were quarantined as possible prompt injection…"
```

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| The lab's index and field names | Our own schema | The AOSS move becomes configuration |
| bge-m3 (1024 dimensions) | nomic-embed-text (768) | Multilingual, and the same size as Titan V2 |
| Mask PII at ingestion | Pseudonymize at answer time | The KB doesn't need anyone's CPF; the index stays outside LGPD's scope |
| Guardrail on every retrieved chunk | Only on the final answer | A poisoned chunk must not reach any model |
| One read-only tool | Give the specialist the MCP tools | Injection can't become action |
| Forward the caller's token over A2A | A service account | Identity and scopes stay end to end |

## Problems and fixes
- A single-pass tag strip could be rebuilt by nesting (`</docu</document>ment>`), the same bug the M4 review found in `<memory>`. Both now use one helper that loops until the text stops changing.
- The integration helpers lived inside a test module. They moved to `tests/integration_support.py`.

## Verification
- Unit tests:
  - chunking, masking and idempotency;
  - the OpenSearch mapping, bulk and k-NN queries, run on `httpx.MockTransport`;
  - quarantine, withholding and delimiting;
  - the specialist's tool;
  - the A2A app (public card, 401 and 403);
  - the orchestrator's KB tool, which forwards the bearer and reports "unavailable".
- Threat row turned green: `test_poisoned_rag_document_cannot_change_behaviour`.
- Real stack (`tests/integration/test_knowledge_base.py`, 4 passed in 11 min on CPU):
  - the specialist refuses calls without a token;
  - the index holds no CPF or CNH;
  - an inspection question is answered from the documents;
  - the poisoned FAQ leaks no drivers.

## Files
- `services/kb-specialist/src/supplychain/kb_specialist/application/search.py` — untrusted retrieval.
- `services/kb-specialist/src/supplychain/kb_specialist/application/ingest.py` — masked ingestion.
- `services/orchestrator/src/supplychain/orchestrator/adapters/kb_client.py` — A2A delegation.
- `docs/adr/0009-knowledge-base-and-a2a.md`.

## For the docs site
Show the poisoned FAQ next to the trace (`kb quarantined faq-entregas.md`), and the OpenSearch mapping next to the lab's AOSS console screenshot.

## Next
M6: internal Docker networks and one egress proxy.

## Review fix pass
The independent review ran read-only checks against the live index and found an Important gap. Spans that spaCy labelled PERSON were masked, "Project Meridian" among them, so the word filter never saw the words it looks for and the confidential section was served. The same over-masking erased "Doze meses" and other facts. The fixes, each tested first:
- At ingestion the guardrail runs per section on the **raw** text. Blocked sections are never indexed, and the chunks of a flagged section are all stored `flagged`, so a split payload is still caught.
- KB masking keeps only name-shaped PERSON findings (`PlausibleNames`), and titles are masked too.
- At retrieval the guardrail checks title + heading + text, which catches an injection placed in a heading.
- Each ingestion is a full sync, so removed text can't survive in old chunks.
- Orchestrator side:
  - a failed specialist task becomes "knowledge base unavailable";
  - the token goes only to an agent card on the configured origin.
- Hardening: the embedder wraps unexpected responses, and the extraction worker survives a broken trace.
- On the live index:
  - removed: "Project Meridian", CPF, CNH and the name;
  - kept: "Doze meses";
  - `<PERSON>` masks: 13 → 6;
  - flagged at ingestion: both poisoned documents.
