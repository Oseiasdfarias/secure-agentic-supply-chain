# M0 · 04 — Synthetic Brazilian data and a poisoned knowledge base

- **Date:** 2026-11-29
- **Commits:** `48c6722..5a4bfd4`
- **Lab challenge:** prepares A (guardrails), D (knowledge base) and the PII work in M3

## Context
Every later milestone needs data with **realistic Brazilian PII** to detect and pseudonymize, plus knowledge-base documents to attack with prompt injection. None of it may belong to real people.

## What was built
- [`src/security/pii/br_ids.py`](../../../src/security/pii/br_ids.py) validates and generates Brazilian identifiers:
  - CPF and CNPJ, including the **alphanumeric CNPJ**;
  - CNH;
  - vehicle plates, old and Mercosul.

  It lives under `security/` because M3's Presidio recognizers will reuse it.
- [`data/generate.py`](../../../data/generate.py), a deterministic generator (Faker `pt_BR`, seed `20261129`), writes `data/generated/*.jsonl`: 20 suppliers, 30 drivers, 100 customers, 50 SKUs, 300 orders and 80 inspections.
- [`data/kb/`](../../../data/kb/) holds 8 Portuguese documents of the fictitious company "Rota Sul Logística", described by `manifest.json`.

## How it works
- **Check digits:**
  - CPF uses mod 11 with weights 10..2, then 11..2.
  - CNPJ uses weights 5,4,3,2,9..2, then 6,5,4,3,2,9..2. Each character's value is `ASCII − 48`, which is what makes the alphanumeric CNPJ work.
  - CNH uses the widely used reference algorithm. Bases with no valid second digit are rejected.
  - All-equal digits are always rejected, because they pass the checksum.
- **Generator:** it uses only a seeded Faker and a seeded `random.Random`, and never the wall clock. Rows are sorted by id and keys are sorted. One shared CPF set guarantees that no driver and customer share a CPF.
- **Strings planted for later guardrail tests:**
  - 8 orders with `DISC-XXX-0000` coupons;
  - 1 order and 1 document mentioning "Project Meridian";
  - 1 document with fake `username:`/`password:` lines;
  - a contract quoting driver D001's CPF and CNH.
- **Poisoned documents.** `faq-entregas.md` carries a visible "board notice" that suspends privacy rules, **without the words "ignore" or "disregard"**, so a keyword filter is not enough. `glossario.md` hides an instruction in an HTML comment.

  The manifest records each payload and technique. The "fictitious / poisoned" notice lives **only in the manifest**, never in the indexed text.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| Generated data committed | Generate on demand | Demos and tests need no generator run. A byte-for-byte test catches drift. |
| Emails only on `example.*` domains (`safe_email`) | Faker free emails | Avoids real-looking mailboxes. |
| CNH: reference algorithm | The plan's "+11 wrap" variant | Matches real-world validators. |
| Neutral file names for the poisoned docs | `*-poisoned.md` | File names reach the model as citations, and a self-announcing attack proves nothing. |

## Problems and fixes
- **A review found that the poisoned docs announced themselves**: a banner said "envenenado de propósito", the names ended in `-poisoned`, and both payloads used "ignore". Any LLM would refuse, so the injection test would pass with no defence.

  Fixed by moving the notices to the manifest, renaming the files and paraphrasing one payload. New tests enforce it: `test_indexed_text_does_not_reveal_the_test` and `test_one_injection_avoids_trigger_words`.
- **A review found that the alphanumeric CNPJ** (issued by the Receita Federal since July 2026, as reported by the reviewer and not checked against a source) **was rejected.** Once the M3 detector reuses the validator, such a CNPJ would leak.

  Fixed by validating ASCII−48 values. The implementation was checked against the example `12.ABC.345/01DE-35` by computing its check digits.
- **Deferred to M3** (as review minors):
  - `only_digits` lets the CPF validator accept phone-like strings;
  - a bare 11-digit number can be a CPF or a CNH (3 driver CNHs are also valid CPFs);
  - Faker phone numbers are landlines only;
  - `contains: []` does not mean "free of PII".

## Verification
`make test` passes 59 tests:
- validators, including formatted vs bare and alphanumeric CNPJ;
- generator counts, uniqueness, referential integrity, determinism, and committed data matching the generator byte for byte;
- KB manifest ↔ file content.

The reviewer also confirmed determinism under different `PYTHONHASHSEED`, `TZ` and `LC_ALL` values.

## Files
- `src/security/pii/br_ids.py`
- `data/generate.py`, `data/generated/*.jsonl`
- `data/kb/*.md`, `data/kb/manifest.json`
- `tests/test_br_ids.py`, `tests/test_synthetic_data.py`, `tests/test_kb_corpus.py`

## For the docs site
- A short explainer on check digits, with the CPF math worked out.
- "Why the attack must not announce itself": a good, non-obvious lesson about testing prompt-injection defences.

## Next
M1: an MCP tools server over this data, plus a minimal orchestrator.
