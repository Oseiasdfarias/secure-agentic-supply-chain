# M4 · 01 — Memory that remembers people without knowing who they are

- **Date:** 2026-11-29
- **Commits:** `1251797..HEAD`
- **Lab challenge:** E

## Context
Until M3 every question was independent. Challenge E adds AgentCore Memory: the agent remembers a preference told in one session when asked in another. Here, memory must not become a second copy of personal data.

## What was built
- `application/memory.py`: model (`Turn`, `MemoryRecord`, `Strategy`, lab namespaces), the `MemoryStore` port, `ExtractMemories`, `ConversationMemory`, session validation.
- `adapters/sqlite_memory.py`, `adapters/llm_extractor.py`, `adapters/extraction_worker.py`.
- `AnswerQuestion` recalls before the agent and stores after it; the Strands adapter maps history to messages and records to a `<memory>` block.
- The AgentCore session header keys short-term memory; `MEMORY_*` settings.

## How it works
```
session A, analyst: "Eu prefiro relatórios detalhados."
  → event stored: user/assistant turns, already pseudonymized
  → (async) extraction → guardrail → pseudonymizer → records:
       supplychain/user/analyst-client/preferences: "Os relatórios devem ser detalhados…"
session B, analyst: "Que tipo de relatório eu prefiro?"
  → trace: {"memory", "recalled", "0 turns, 2 records"}
  → "Você prefere um relatório detalhado."
```

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| SQLite with AgentCore's API shape | mem0, Redis | Faithful to the lab; one file, no new service |
| Actor from the token | Actor in the payload | A caller could read someone else's memory |
| Extracted records pass guardrail + pseudonymizer | Trust the extractor | Records are replayed into prompts (memory poisoning) and models leak |
| Store fails → answer without memory | Fail closed | Memory holds only pseudonyms and is not a control |
| Lexical retrieval | Embeddings | Enough for preferences; embeddings arrive with M5's OpenSearch |

## Problems and fixes
- Every guardrail step emits a `passed` event, so "drop if any prompt_attack event" dropped everything: the rule is now "blocked or any `flagged` event".
- `REQUEST_TIMEOUT` never reached the model (the composition root did not pass it): fixed with a test. A long tool-using answer from the 3B model on CPU takes over 200 s.
- Like in the AWS lab, the model treated "I prefer detailed reports" as a request and produced a report; the event was stored and the preference extracted anyway.
- Known issue seen in the test: spaCy tags some capitalised words in markdown lists ("Estoque", "Categoria") as PERSON, so replies show extra `<PERSON_n>` tokens. It is over-protection, not a leak; to tune with the detector later.

## Verification
- Unit: `test_sqlite_memory.py` (12), `test_extract_memories.py` (7), `test_conversation_memory.py` (13), extractor and scheduler tests.
- Attack row turned green: `test_memory_stores_only_pseudonyms` reads the database, WAL and shared-memory files after a turn with a CPF and a name, and a leaking extractor: no raw value on disk.
- Integration: `test_memory_recalls_a_preference_in_a_new_session` on the real stack (Keycloak, Valkey, gateway, Ollama).

## Files
- `services/orchestrator/src/supplychain/orchestrator/application/memory.py` — memory model and services.
- `services/orchestrator/src/supplychain/orchestrator/adapters/sqlite_memory.py` — the store.
- `docs/adr/0008-memory.md` — decisions.

## For the docs site
Two chat panes side by side (session A, session B) with the records table in between, namespaces highlighted. Show that the database holds `<PERSON_1>` where the user typed a name.

## Next
M5: OpenSearch knowledge base, ingestion, the A2A kb-specialist and the poisoned documents.

## Review fix pass
An independent review found no Critical issues and four Important ones. Each fix began with a failing test.
- **Nested tags:** a record could close the `<memory>` block (`</mem</memory>ory>`). A shared `neutralize_tag` now removes tags on the canonical view until nothing changes. It also protects the kb-specialist's `<document>` elements.
- **Flagged replies were stored as history:** a reply the output guardrail flagged would have been replayed as the assistant's own words. Such replies are no longer stored.
- **Unbounded extraction:** each session id started its own timer and LLM call, and the session id comes from the caller. There is now one worker thread with a bounded, deduplicated queue. Extra work is dropped and counted, and failures are logged by type.
- **Log regressions from the M3b fix:** numbers and identifiers split across arguments got through, and `%d` with a `Decimal` broke a log line. The factory now masks the formatted line, and only `uvicorn.access` keeps its argument tuple.
- Minors fixed along the way:
  - the extractor parser read the next line as a value;
  - `Secret:` and `Credenciais:` followed by ordinary words no longer block an answer;
  - `fold` no longer caches raw prompts in process memory;
  - an actor id can't reshape a namespace.
