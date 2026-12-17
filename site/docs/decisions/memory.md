# Memory: short-term events, long-term records, semantic recall and consolidation

<small>ADRs [0008](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0008-memory.md), [0024](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0024-semantic-memory-and-consolidation.md), [0026](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0026-people-conversations-and-operators.md) · report [memory-compare.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/memory-compare.md)</small>

## 1. The business problem
An assistant that forgets that "supplier S001 is late on Fridays" makes people repeat themselves. One that remembers wrongly, merging S001's delay into S002, gives a confident, wrong answer. Memory also stores what people said, which is personal data with a retention period and an erasure duty.

## 2. Technical context
The memory follows AgentCore Memory's shape, behind a port:

- **short-term:** events (turns) per actor and session, expiring after 30 days, which is the pseudonym TTL;
- **long-term:** records extracted asynchronously by a model, in namespaces per actor and strategy (semantic, preferences, summary).

Before P08, recall ranked by shared words, and deduplication was exact only.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| Vectors in OpenSearch | Scales | A network hop and a second copy of personal data outside the erasure flow |
| **Vectors in the SQLite file, cosine in Python** (chosen) | One file, one erasure transaction; hundreds of records per namespace | Does not scale to millions |
| Consolidate by cosine ≥ 0.9 | Simple | **Measured wrong:** bge-m3 gives 0.93 to "S001 is late" vs "S002 is late" |
| **Cosine ≥ 0.92 and the same identifiers** (chosen) | No wrong merge in the eval | A paraphrase that changes a name is kept twice |
| An LLM decides "same fact?" | Most accurate | A model call per fact, reading user-influenced text |

## 4. Decision and why
- **Identity and content.**
    - The actor comes from the verified token. The session id is AgentCore's header.
    - Memory stores **only pseudonyms**, and a blocked or flagged turn is not stored, because it would be replayed later as the assistant's own words.
- **The actor is a person (ADR 0026).** The agent runs on a machine token that every analyst shares, so the BFF signs a short statement of who is asking, and the memory is keyed by `client@person`. The panel's saved conversations are the same events read as a chat: pseudonymized, 30 days, and reached by the same erasure.
- **An emptied vault unlinks old pseudonyms.** After a local Valkey restart the numbering starts again, so stored tokens become `[CPF]` instead of naming another customer.
- **Extraction.** An extracted record is untrusted model output, so it passes the output guardrail and the pseudonymizer before it is stored (memory poisoning).
- **P08.**
    - Records get bge-m3 vectors, tagged with the model that made them, and recall ranks by cosine.
    - A new fact that reaches cosine ≥ 0.92 with a stored one **and has the same identifiers** updates it. Identifiers are codes, pseudonym tokens and names past the sentence start.
- **Degradation.** If the embedder fails, memory works as before (word overlap), and the vectors are filled at the next recall.
- **Erasure deletes the vectors too,** in the same transaction.

## 5. Measured numbers
23 later-session questions and 16 consolidation pairs:

| Metric | Lexical (before) | Semantic |
|---|---|---|
| hit@1 | 0.261 | 0.826 |
| hit@5 (what the prompt gets) | 0.609 | 1.0 |
| Duplicates (paraphrase kept twice) | 1.0 | 0.125 |
| Wrong merges (a fact lost) | 0 | 0 |

**The threshold came from the measured margin.**

- At 0.9, "S003 had quality problems" merged with "S003 was late" (0.901).
- Paraphrases start at 0.925.
- A lost fact costs more than a duplicate line, so the threshold is 0.92.

## 6. Failure modes
- **The store fails:** the answer goes on without memory, and the trace says `memory unavailable`. Memory is a convenience, not a security layer.
- **The embedder fails:** recall falls back to word overlap, and the vectors are backfilled later.
- **Contradictions** ("prefers tables" vs "prefers charts", 0.87): both stay. That needs a supersede rule or an LLM merge; it is open.

## 7. On AWS
AgentCore Memory with semantic, preference and summary strategies does extraction and consolidation as a managed service. The eval scores any `MemoryStore`, so the managed strategy can be measured on the same cases.

## 8. How to tell it
- **30 seconds:** "Short-term events and long-term records, the AgentCore Memory shape. Recall is by embeddings, and consolidation updates near-duplicates. I measured the threshold first: cosine alone merged two suppliers, so the rule also requires the same identifiers."
- **2 minutes:**
    - the two tiers;
    - memory poisoning, and why extracted records pass the guardrail;
    - the eval;
    - the two errors and their different costs;
    - erasure covers vectors.
- **Deep dive:**
    - the identifier rule;
    - backfill and model tags on vectors;
    - why SQLite and not a vector database at this scale.

## 9. Likely questions
- **"How do you design memory for an agent?"**
    - Separate events from extracted knowledge.
    - Retrieve by meaning, and consolidate instead of appending.
    - Bound what goes into the prompt (top 5).
    - Treat memory as untrusted input, and put every derived artefact in scope for deletion.
- **"What is memory poisoning?"** Text that gets written into memory and is replayed in later sessions as trusted context. Here, records pass the output guardrail, flagged turns are not stored, and records are pseudonymized.
- **"Why not just a long context window?"** Cost and latency grow with every turn, old sessions are gone, and personal data sits in every prompt.

## 10. At scale
- A vector index (or AgentCore Memory).
- Time decay in ranking.
- Supersede rules for contradictions.
- Per-namespace caps with summarization.
- A cache for the query embedding within a request.
