# Privacy by design: pseudonyms, not masks, and erasure on request

<small>ADRs [0006](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0006-pii-layer.md), [0012](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/docs/adr/0012-erasure-on-request.md) · policy [data-classification.yaml](https://github.com/oseiasdfarias/secure-agentic-supply-chain/blob/develop/policy/data-classification.yaml)</small>

## 1. The business problem
Supply-chain data is full of personal data:

- customers' CPF, drivers' CNH, plates;
- names, phones, addresses.

Sending it to a model, a log or a trace means more processing of personal data under LGPD (art. 6: necessity and security), and possibly an international transfer if the model is hosted abroad. LGPD art. 18 also gives the data subject the right to have their data deleted, and "it is somewhere in the logs" is not an answer.

## 2. Technical context
The model needs to reason about "the same customer" across a conversation, and the tools need the real CPF to query orders. Masking everything to `<CPF>` breaks both.

## 3. Options considered
| Option | For | Against |
|---|---|---|
| Mask (`<CPF>`) | Simple | The model cannot tell two customers apart, and the tools cannot query |
| Format-preserving encryption | Reversible | The model still sees something that looks like a CPF, and keys sit near the model |
| **Pseudonymize to actor-scoped tokens, with a vault** (chosen) | The model reasons over `<CPF_1>`; the tools resolve it at the edge; erasure is one delete | A vault to run; detector recall bounds everything |

## 4. Decision and why
- **Detection.**
    - Presidio with Brazilian rules for CPF, CNPJ, CNH, plates, phones and addresses. **Check digits are validated**, not just the shape.
    - spaCy is used for PERSON only.
    - The policy is data: `pseudonymize | mask | block | allow` per type.
- **Tokens.**
    - Tokens are numbered per **actor** (OAuth client): `<CPF_1>` for one persona means nothing to another.
    - The vault (Valkey) maps HMAC(value) → token, and token → AES-encrypted value.
    - There is one ACL user per service. The orchestrator can tokenize but never read a value back.
- **Resolution at the edge.** The tools gateway resolves tokens in tool arguments and pseudonymizes the results. The model and memory only ever see tokens.
- **Reveal is a human action.** It lives in the panel, needs the write scope, is audited, and is never a tool of the model.
- **Erasure:**
    - `POST /api/erasures` with the CPF;
    - the vault deletes the forward and reverse keys in one `DEL` for every actor, and memory records that mention the token are purged, **including their embeddings** (P08);
    - copies of the token in logs become orphans that resolve to nothing;
    - token numbers are never reused, so an old `<CPF_3>` can never come to mean someone else.

## 5. Measured numbers
| What | Value |
|---|---|
| PII detector recall / precision (35 cases) | 0.966 / 0.875 |
| Agent privacy check (real values reaching the model) | 1.0 (none) |
| Retrieval leaks (personal data or secrets reaching the model) | 0 of 37 |

## 6. Failure modes
- **Detector misses a value:** it is not pseudonymized. Recall (0.97) bounds this. The model routing rule (P11) also depends on it, as the ADR says.
- **Over-masking:** some capitalised Portuguese words are tagged as names. The answer becomes less useful, not less safe.
- **Vault down:** fail closed, 503. A privacy layer that fails open is no layer.

## 7. On AWS
- The vault becomes ElastiCache Serverless (Valkey) with IAM auth, or DynamoDB with KMS.
- The keys go to Secrets Manager.
- Bedrock Guardrails' sensitive-information filter is a second net, not the primary layer: it masks without the actor-scoped tokens the tools need.

## 8. How to tell it
- **30 seconds:** "The model never sees a CPF. It sees `<CPF_1>`, scoped to the person asking. The tools resolve it at the edge. Erasure deletes the vault link in one operation, which orphans every copy in logs."
- **2 minutes:**
    - why masking breaks reasoning and queries;
    - actor scoping (no cross-persona correlation);
    - one ACL user per service;
    - reveal as a human action;
    - erasure and why token numbers are never reused.
- **Deep dive:**
    - check-digit validation;
    - one canonical form per value (fullwidth digits);
    - the eraser's Valkey ACL (`+get +del`, no `SET`, never reads a value);
    - memory and vectors in scope.

## 9. Likely questions
- **"Isn't a hosted model a transfer of personal data?"** Only tokens leave. On top of that, conversations classified as confidential are routed to a local model (ADR 0021).
- **"Why not delete the logs too?"** Rewriting every log store is fragile, and you never find every copy. Deleting the single link makes every copy meaningless, and that is provable.
- **"What if the model writes a CPF it invented?"** The output pipeline pseudonymizes what the model writes before it is stored or shown.

## 10. At scale
- A subject-access lookup in the system of record, to erase names, phones and e-mails, not just the CPF.
- Retention periods for audit events.
- A DPIA (data protection impact assessment) record per model provider.
- Key rotation with re-encryption.
