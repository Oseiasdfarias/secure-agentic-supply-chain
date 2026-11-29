# ADR 0008 — Memory in the shape of AgentCore Memory, holding pseudonyms only

- **Status:** accepted · 2026-11-29

## Context
Lab challenge E gives the orchestrator memory with AgentCore Memory:
- **short-term** raw events per `actorId` and `sessionId`, with an event expiry (30 days);
- **long-term** records that built-in strategies extract asynchronously into three namespaces (`supplychain/user/{actorId}/semantic`, `…/preferences`, `…/session/{sessionId}/summary`).

Memory is also where personal data can quietly pile up and outlive its purpose (LGPD minimisation and retention). It is a new path for indirect prompt injection, too: anything stored is put back into a later prompt.

## Decision
**Same shape as AgentCore Memory, behind a port.**
- `MemoryStore` sits in the orchestrator's application layer: `create_event`, `list_events`, `save_records`, `retrieve_records`.
- `SqliteMemoryStore` is the local adapter:
  - the memory id follows AgentCore's rule (`[a-z0-9_]+`, no hyphen), and the event expiry is 3–3650 days;
  - every statement is parameterised;
  - the file is created with mode 0600 and runs in WAL mode;
  - each call opens its own connection, so the request thread and the extraction worker don't share one.
- Env vars follow the lab: `MEMORY_ID`, plus `MEMORY_DB_PATH`, `MEMORY_EVENT_EXPIRY_DAYS` and `MEMORY_EXTRACTION_DELAY_SECONDS`. An empty `MEMORY_ID` turns memory off.

**Identity from the token, the session from AgentCore.**
- `actorId` is the verified token's `client_id`, never a field of the payload. Two personas sending the same session id see different memories.
- `sessionId` is AgentCore Runtime's own header (`X-Amzn-Bedrock-AgentCore-Runtime-Session-Id`). It is validated as `[A-Za-z0-9_-]{1,128}`, and a bad one is refused before anything runs.

**Memory stores only pseudonyms.**
- An event is the pseudonymized prompt plus the released, re-pseudonymized reply.
- A turn blocked on input or output is not stored, and neither is a reply the output guardrail **flagged** (it would be replayed later as the assistant's own words).
- Pseudonym tokens are scoped to the actor (ADR 0006), so `<PERSON_1>` stays the same person across this actor's sessions, and the agent can reason about "the same customer" without ever holding the name.

**Extraction as untrusted model output.**
- `ExtractMemories` runs after a delay on **one** worker thread (`ThreadExtractionScheduler`). Repeated calls for one session collapse into one run. The queue is bounded (100 sessions) and extra work is dropped and counted, because the session id comes from the caller: without the bound, a client inventing ids could start an LLM call per request. Failures are logged by type only.
- The local `LlmMemoryExtractor` asks the configured model for `FACT:` / `PREFERENCE:` / `SUMMARY:` lines. Anything else is ignored, with at most 10 items of 300 characters.
- Each item passes the **output guardrail**: blocked or flagged items are dropped (memory poisoning). It then passes the **pseudonymizer**, which catches what the model leaked.

**Recall as data, not instructions.**
- History becomes Strands messages, alternating and starting with the user.
- Records go into the system prompt inside one `<memory>` block that says it is data. A record cannot close the block: tags are removed on the canonical view (fullwidth brackets, invisible characters) until nothing changes, so nesting such as `</mem</memory>ory>` cannot rebuild one (`security.guardrails.delimit`).

**Memory is a convenience, not a security layer.** If the store fails, the answer goes on without memory and the trace says `memory unavailable`. Security layers fail closed; memory degrades.

## Consequences
- **People who share a persona share an actor.** Every analyst is `analyst-client`, so the session id is the only thing that separates their short-term memory, while long-term records are shared. The BFF (M7) must generate session ids on the server, unguessable, and bind each one to the logged-in person.
- **Retention:**
  - events expire with the pseudonym TTL (both 30 days), so an expired conversation leaves no reversible token;
  - long-term records "do not expire", as in the lab, but they hold only tokens, and once those tokens expire in the vault the records can no longer be linked to a person;
  - this supports anonymization, but does not prove it (LGPD Art. 12, see the README);
  - the vault refreshes a token's TTL each time it is used, while an event's expiry is fixed when it is written, so a token can outlive the event that first used it, never the other way round. `MEMORY_EVENT_EXPIRY_DAYS` and `PSEUDONYM_TTL_SECONDS` are separate settings, so keep them equal;
  - expired events are purged when the service starts and hidden from reads afterwards. A periodic purge belongs to the deployment (a scheduled job).
- **Retrieval** is lexical (word overlap on folded text), not semantic. That is enough for preferences and a small number of facts. The port lets an embedding store or AgentCore Memory replace it.
- **Extraction quality** depends on a 3B local model. It extracted the lab's preference in the end-to-end test, but it is slow on CPU (minutes).
- **Moving to AWS** means swapping the adapter for the `bedrock-agentcore` memory client with the same namespaces. The use case does not change.
