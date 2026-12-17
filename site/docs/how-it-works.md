---
hide:

  - navigation
---

# How it works

This page follows one question from the browser to the answer. Each step names the layer that acts on it, and the trace event it adds when there is one.

{{diagram:request-flow}}

## 1. The panel and its backend

The person picks a **persona** (analyst or supervisor) and types a question. The browser holds no secret and no token, only a random session cookie. The **backend for frontend (BFF)** holds each persona's OAuth2 client secret. It gets an access token from the identity provider (client credentials grant) and calls the orchestrator with that token and a separate, random session id.

## 2. Authentication at the agent

The orchestrator verifies the JWT on every call: the signature against the identity provider's published keys, the issuer, the expiry and the client. The token decides who is asking. The **actor** used for memory and for pseudonyms comes from the token, never from the request body. A request without a valid token stops here with `401`.

## 3. Input guardrail

The question passes a chain of checks that mirrors an Amazon Bedrock Guardrail policy:

- **Prompt attack detection:** instruction overrides, role play, system prompt extraction, base64-encoded payloads and hidden markup, in Portuguese and English.
- **Denied words and topics**, such as an internal project codename.
- **Content filters** for violence, hate and insults.
- **Credentials:** passwords and usernames in any common format.
- **Custom patterns:** for example, discount codes such as `DISC-ABC-1234`.

The text is normalised before matching, so Unicode tricks don't slip through: invisible characters, look-alike letters from other alphabets, fullwidth digits and odd dashes. A blocked question gets the policy's fixed message, and the model is never called.

## 4. Pseudonymization

A detector built on Presidio with a Portuguese language model, plus custom recognizers that **validate the check digits** of CPF, CNPJ and CNH, finds the personal data in the question. Each value is replaced by a stable token such as `<CPF_1>` or `<PERSON_2>`:

- The same person gets the same token across this actor's sessions, so the model can still reason about "the same customer".
- The real value is stored **encrypted** (AES-GCM) in the vault, found by an HMAC of the value, and expires after a configured time.
- The orchestrator can create tokens but can **never read** real values back (enforced by the vault's access control).

## 5. Memory recall

If memory is on, the orchestrator recalls two kinds of memory, both keyed by the actor from the token:

- **Short-term:** the recent turns of this session, which become the conversation history.
- **Long-term:** facts, preferences and session summaries extracted earlier, inserted into the prompt inside a block marked as *data, not instructions*.

## 6. The agent loop

The orchestrator agent (Strands Agents) sends the pseudonymized question to the LLM with its tools. The model decides which tools to call:

- **Business tools** over MCP: inventory, suppliers, quality inspections and orders, plus a write action (reorder). Each call carries the **caller's** token, and the gateway checks the scope of each tool.
- **The knowledge base**: document questions are delegated to the **kb-specialist** agent over the A2A protocol, again with the caller's token.

## 7. Inside the tools gateway

The gateway is the only component allowed to turn `<CPF_1>` back into a real CPF to query the data. Before a tool result goes back to the model, the gateway pseudonymizes the personal data in it with the same vault. The model only ever sees tokens.

## 8. Inside the knowledge-base specialist

The specialist embeds the question, searches by vector (k-NN) and by keyword (BM25), fuses the two rankings (RRF), and passes **every retrieved chunk** through the guardrail before its own model sees it:

- chunks with credentials or forbidden terms are **withheld**;
- chunks that look like prompt injection are **quarantined**;
- the rest are wrapped as `<document>` elements that the prompt calls data.

Its only tool is that search, so even a successful injection could change words, never actions.

## 9. Output guardrail

The draft answer passes the output side of the guardrail: denied words, credentials, discount codes (masked), content filters, and prompt-attack detection (a reply can carry an injection it read). Any personal data the model produced anyway is pseudonymized again.

## 10. Remember and answer

The released, pseudonymized turn is stored in short-term memory, unless the reply was flagged. A background worker then extracts long-term records from it (again through the guardrail and the pseudonymizer). The answer goes back with the **security trace**, which the panel shows as coloured chips. The side panel follows the latest answer; clicking an earlier answer shows that answer's trace, and *Latest* goes back. If the person is the supervisor, each token in the answer is a button: clicking it **reveals** the real value on screen and writes an audit line with who revealed what type of data, never the value itself.

When a customer asks for their data to be deleted (LGPD Art. 18, VI), the supervisor sends their CPF to `POST /api/erasures`. For every actor, the vault finds the CPF's token through the HMAC lookup, the actor's memory forgets every event and record that mentions it, and only then is the mapping deleted. If the memory is down, nothing is erased and the call can be repeated. Copies in logs stay, but they point at nothing, and the number is never given to anyone else. The audit log gets a receipt, never the CPF.
