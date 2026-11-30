# ADR 0006 — PII layer: Brazilian detection, an encrypted vault, pseudonymization at both hops

- **Status:** accepted · 2026-11-29

## Context
The design's core promise is that personal data never reaches the LLM in clear and never sits in clear outside one trusted place. ADR 0004 left three known gaps for this layer:
1. validation errors echo values;
2. the user's own prompt reaches the LLM unfiltered;
3. company names can be people's names.

## Decision
**Detection (`PresidioDetector`):**
- Microsoft Presidio with the spaCy `pt_core_news_sm` model.
- **Brazilian identifiers have our own rules, confirmed by the domain value objects:**
  - CPF, CNPJ (including alphanumeric), CNH (only with a context word), plates (excluding `SKU-…`), phones and addresses;
  - the address rule is built from the logradouro types;
  - a check digit must be valid, not just the shape.
- The rules are one data table (`_Rule`: entity, regex, acceptance test, score).
- From spaCy, **only PERSON** is used. Its LOCATION and ORGANIZATION labels were noisy in Portuguese, and a city or a company is not personal data on its own.
- Names are complemented by two generic Portuguese rules: a title before a name, and a cue word ("cliente", "motorista", "contato", …).
- Spans that aren't name-shaped are dropped.

**Policy as data:** `policy/data-classification.yaml` maps each type to `pseudonymize | mask | block | allow`.

**Pseudonymizer (application service):**
- de-overlaps findings (longest span, then score);
- numbers tokens in reading order, **scoped to the caller** (`<CPF_1>` for one client is meaningless for another);
- resolves tokens in text and in nested tool arguments;
- leaves unknown or foreign tokens untouched.

**Vault:**
- **Valkey**, with no persistence locally.
- `pii:{actor}:fwd:{HMAC(type|value)}` → token: a value is never part of a key name.
- `pii:{actor}:rev:{token}` → AES-GCM with **aad = actor|token**, so a ciphertext copied elsewhere fails to decrypt.
- Every key has a TTL, refreshed on use. The default is 30 days, equal to the memory expiry.
- **Numbers are never reused:** the `seq` counter has no TTL, and `rev` is written with `SET NX` (retrying with the next number on a collision). A live token can therefore never be re-assigned to another value. A review reproduced that bug against real Valkey with the first design, where the counter had a TTL.
- `SET NX` on `fwd` prevents duplicate tokens under concurrency.
- **ACL matrix:** the default user is off. The `orchestrator` user can tokenize but has **no read on `rev`** (NOPERM). The `gateway` user can resolve. The ACL file holds SHA-256 password hashes.

**Structural tokenization first, NER as a safety net:**
- Views that carry people declare `PERSONAL_FIELDS` (field → type), and the tool tokenizes those fields before serialising.
- A review measured the earlier NER-only path on JSON values (`"driver_name": "…"` has no cue words): **1/3 of driver names leaked**. With structural tokenization, every one of the 300 orders and 100 customers is covered, tested with a detector that detects *nothing*, so the guarantee does not depend on NER.

**Two boundaries:**
1. **Orchestrator:** the prompt is pseudonymized before the agent sees it (closes **gap 2**).
2. **Gateway:** one MCP `ServerMiddleware` around every `tools/call`:
   - pseudonyms in arguments are resolved;
   - values resolved for this call are put back as their tokens if a result echoes them;
   - personal data in results is pseudonymized (NER over the text, as a safety net);
   - non-text content (images, embedded resources) is refused;
   - pre-tool validation errors are replaced with `invalid arguments for <tool>` (closes **gap 1**).

   Tools are text-only (`structured_output=False`), so no `structuredContent` copy bypasses it.

**Fail closed:** if the vault or the detector fails, the request answers `security layer unavailable` and nothing is sent on with raw text.

**Gap 3 (EI company names):** PERSON detection runs over every tool result, including supplier names. It is only partially closed, because recall depends on the sentence shape (see Consequences).

## Known risks (accepted for now)
- **The orchestrator holds the AES key and may write any actor's `rev` keys.** "Cannot read real values" is enforced by the Valkey ACL, not by cryptography. A compromised orchestrator could point tokens at other values. The upgrade is asymmetric encryption: the orchestrator encrypts with a public key and the gateway decrypts.
- **Tokens are sequential and scoped to the OAuth client** (every analyst shares `analyst-client`) for 30 days. A prompt-injected model could enumerate `<CPF_1..N>` through `customers___find_orders_by_cpf`. Per-user actors come with user login (M7).
- **The MCP SDK logs `str(exc)` for unexpected tool exceptions.** After argument resolution these could contain real values. They stay in the gateway's (trusted) logs, and M3b's anonymizing log filter covers them.
- **Over-redaction:** some business numbers can look like phones (`NF 1234 5678`) or plates (`ISO9001`), and company names starting with Vila/Jardim/Parque can look like addresses. This fails safe for privacy, at a cost in utility.

## Consequences
- **Measured on the synthetic data:**
  - identifiers (CPF, CNPJ, CNH, plate, phone, email): **100%** recall, no false positives on this dataset's business ids. CPF is also found with spaces or dashes as separators, glued to letters (`cpf52998224725`), or written in full-width digits, and unformatted mobiles are found too;
  - addresses: 0.99;
  - names: 1.0 after a cue word and 0.68–0.95 without one. The weakest case is a name at the start of a sentence after an adverb.

  **Names in free text can still leak in unusual positions.** Names in tool results are tokenized structurally. The upgrade path is `pt_core_news_lg` (about 550 MB).
- The gateway image grew from 254 MB to 935 MB (spaCy + Presidio). A slimmer image is a later optimisation.
- Answers shown to the user contain tokens. Revealing real values is a supervisor action in the BFF (M7).
- A Valkey restart drops every pseudonym locally, by design (no persistence).
- **Superseded in part by ADR 0012:** values are now put into a canonical form before the HMAC (a CPF in any spelling is one key), and mappings can be erased on request.
