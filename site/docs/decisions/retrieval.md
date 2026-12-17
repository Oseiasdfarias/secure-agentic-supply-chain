# Retrieval: a specialist agent over A2A, hybrid search, and a reranker behind the guardrail

<small>ADRs [0009](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0009-knowledge-base-and-a2a.md), [0023](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0023-hybrid-retrieval-rrf-and-reranker.md) · report [retrieval-compare.md](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/evals/reports/retrieval-compare.md)</small>

## 1. The business problem
Analysts ask about procedures: return windows, supplier onboarding, discount rules. These answers live in documents, not tables. Three things can go wrong:

- a wrong answer here is a wrong decision with a contract behind it;
- the documents themselves are an attack surface: one poisoned page can carry instructions;
- documents contain personal data (a contract names a person) that the model has no reason to see.

## 2. Technical context
- **The agent.** A second agent, the KB specialist, answers from the documents. It is exposed to the orchestrator over **A2A**, as in the lab.
- **The store.** OpenSearch uses the same index mapping as a Bedrock Knowledge Base, with bge-m3 embeddings: 1024 dimensions, multilingual, the size of Titan v2.
- **Before P09:** k-NN only, top 4.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| k-NN only (before) | Simple | Embeddings blur codes, numbers and names |
| BM25 + k-NN with weighted scores | Tunable | Two score scales; weights to tune and maintain |
| **BM25 + k-NN fused by RRF (k=60), in the application** (chosen) | No weights; the same code against OpenSearch, AOSS and the evals | A second query per question (milliseconds) |
| Cross-encoder reranker | The standard quality gain | torch and a 2 GB model; the disks were 92% full |
| **Reranker as a port; locally a listwise LLM** (chosen, off by default) | Bedrock rerank on AWS | Slow on CPU |

## 4. Decision and why
- **Ingestion screens before it indexes.**
    - The guardrail runs on each section's raw text. A blocked section (credentials, denied words) is never indexed, and a prompt-attack section is indexed but **flagged**.
    - Then every personal type is **masked**, so the index never holds personal data.
- **Search.**
    - 20 candidates from each retriever, fused by Reciprocal Rank Fusion: score = Σ 1/(60 + rank).
    - The top 4 are screened again: flagged chunks are **quarantined**, secrets withheld.
- **The reranker sits behind the guardrail.**
    - It sees only screened, masked text, in `<passage>` elements it cannot close.
    - Its answer is used only as a list of indices.
    - If it fails or is slow, the fused order stands, and the trace says `degraded`.
- **Containment.** The specialist has one read-only tool. A poisoned document can change words, never actions.

## 5. Measured numbers
37 questions, 12 of them exact-term (codes, numbers, set phrases):

| Retriever | hit@1 | MRR | leaks | p95 |
|---|---|---|---|---|
| k-NN | 0.969 | 0.984 | 0 | 7 ms |
| **Hybrid (default)** | 0.969 | 0.984 | 0 | 8 ms |
| Hybrid + LLM rerank (qwen2.5:3b, CPU) | 0.938 | 0.938 | 0 | 117 s |

**Reading the table.**

- Hybrid ties k-NN on 32 clean chunks. It stays on by default for what embeddings are known to miss as the corpus grows.
- The reranker lost one case: the code it should match had been masked by the guardrail before it read the text. That is the security trade, made visible.

## 6. Failure modes
- **The index lacks the keyword field** (created before P09): keyword search finds nothing, and retrieval silently falls back to k-NN until `make ingest`.
- **The specialist is down:** the orchestrator answers without documents, and the trace says so.
- **The poisoned glossary:** it is quarantined. It is also a known failure in hit@1: the right answer was in a poisoned chunk, and withholding it is correct.

## 7. On AWS
- A Bedrock Knowledge Base with Titan v2 over OpenSearch Serverless, through a `VectorStore` adapter that is still to write.
- Bedrock rerank models behind the same `Reranker` port.
- The specialist runs as its own AgentCore Runtime with the A2A protocol.

## 8. How to tell it
- **30 seconds:** "Hybrid BM25 plus vectors fused by RRF, with a reranker port. I measured each stage: hybrid tied k-NN on this corpus, and the LLM reranker lost one case because it reads masked text. Every chunk is screened before any model, the reranker included, sees it."
- **2 minutes:**
    - ingestion screening and masking;
    - RRF and why not weighted scores;
    - the three-way comparison;
    - quarantine;
    - the read-only specialist.
- **Deep dive:**
    - the first hybrid run was worse, because BM25 indexed only the body (parity of what each retriever sees);
    - the two views of retrieval (raw ranking vs delivered);
    - the A2A boundary.

## 9. Likely questions
- **"The right document exists but the answer is wrong. How do you debug it?"** Split it into stages and look at each one:
    - the raw ranking (hit@k): an embedding or chunking problem?
    - what was delivered after screening: quarantine?
    - then the generation: is the answer grounded in the delivered text?

    The suite reports the first two separately.
- **"Why a separate agent and not a tool?"** It is a trust boundary. Documents are untrusted input, and the specialist that reads them has no business tools.
- **"Why RRF?"** BM25 and cosine live on different scales. RRF uses ranks only: no weights to tune, and robust.
- **"Would you rerank in production?"** Yes, with a cross-encoder or a Bedrock rerank model: tens of milliseconds, not two minutes on a CPU LLM.

## 10. At scale
- Metadata filters (document type, validity date).
- Chunking by semantic section with overlap.
- Incremental ingestion with tombstones.
- A cross-encoder reranker.
- Per-tenant indices.
- Answer-groundedness checks (citations to chunk ids).
