# M3 · 01 — Detecting Brazilian personal data

- **Date:** 2026-11-29
- **Commits:** `73362bb..9ea486d`
- **Lab challenge:** A (+ the LGPD extension)

## Context
The lab's Bedrock Guardrail masked USERNAME and blocked PASSWORD. Here the goal is wider: find Brazilian personal data in free text and in tool outputs, accurately enough to pseudonymize it before any LLM sees it.

## What was built
- `security.pii.model`: `PiiType` (CPF, CNPJ, CNH, PLATE, PHONE, EMAIL, PERSON, ADDRESS), `Finding` and the token regex.
- `security.pii.policy` with `policy/data-classification.yaml`: the action per type.
- **`PresidioDetector`:** Presidio + spaCy pt, plus one `BrazilianRecognizer` driven by a rule table.

## How it works
- **Each rule** is a regex plus an acceptance test. The identifiers' tests are the **domain value objects** (`Cpf.is_valid`…), so a CPF-shaped number with a wrong check digit is not a CPF.
- **CPF and CNH overlap:** 3 driver CNHs are also valid CPFs. CNH needs a context word, and on the same span CNH's higher score wins.
- **Plates:** `SKU-0013` has the old-plate shape, so `SKU`/`DIS` prefixes are excluded.
- **Addresses:** the Faker data uses Pátio, Quadra, Recanto, Largo… so the rule uses the full list of logradouro types, with the number optional.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| A rule table in one recognizer | Six `PatternRecognizer` subclasses | One line per rule; a lot less code. |
| spaCy for PERSON only | Use all spaCy labels | The recon showed "placa PWM0A96" as LOCATION and "tel" as ORGANIZATION. |
| Extra name rules (title, cue word) | Trust spaCy sm | spaCy sm recall was 0.80. |
| Measure name recall on four sentence shapes | One template | The first template contained a cue word ("para") and reported 1.0, which flattered the result. |

## Problems and fixes
- **Name recall looked perfect but wasn't.** The template "Entregar **para** {name}" triggered our own cue rule. Measured honestly:

  | Sentence shape | Recall |
  |---|---|
  | with a cue word | 1.0 |
  | "{name} pediu…" | 0.91 |
  | "Ontem {name}…" | 0.68 |
  | "O pedido de {name}…" | 0.95 |

  The test asserts a mean ≥ 0.85 and a minimum ≥ 0.60, and the limitation is in ADR 0006.
- **spaCy tagged a JSON `{` as a person**, which broke a tool's JSON after pseudonymization. Spans that aren't name-shaped are now dropped (`test_json_punctuation_is_never_a_person`).

## Verification
- **Every** CPF, CNPJ, CNH, plate, phone and email in the dataset is detected with the right type.
- Addresses: 0.99.
- No findings on `SKU-0013 / O0042 / S014 / C001 / D001 / dates / prices / DISC codes`.
- Existing tokens are never re-detected.
- CPF variants (`CPF:52998224725.`, lowercase, in parentheses) are detected.

## For the docs site
- "Shape is not enough": show a CPF with a wrong check digit being ignored.
- Show the honest recall table, and the story of the template that flattered the result.

## Next
The vault (entry 02).
