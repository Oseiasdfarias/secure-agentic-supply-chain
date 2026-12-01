# M9 · 06 — A business section for the documentation site

- **Date:** 2026-12-01
- **Lab challenge:** —

## Context
The site explained how the system works, for engineers. Nothing translated it for the people who decide whether an AI assistant may touch operational data: product owners, privacy officers, executives. The author also wanted to practice turning the technical story into a business one, without contradicting the LGPD.

## What was built
A "For business" section, in English and Brazilian Portuguese:
- **The business problem:** the situation, the five risks that make companies hesitate (each tied to an LGPD article), the approach in a table, what the business gets, and what the project is not.
- **LGPD in practice:** what the law asks, what the system does and where to check it; what the system does *not* cover; what stays with the organization (legal basis, privacy officer, impact report, retention).
- **Scenarios:** six situations, including a customer's deletion request step by step.
- **Talking about it:** the pitch at 10 seconds, 30 seconds and 2 minutes; a glossary from technical to business terms; the questions to expect by role; claims to avoid and what to say instead.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| A section of the site, not a separate file | A PDF or a README chapter | It stays next to the technical pages, is translated with them and is linked from the README. |
| Every claim says "supports", never "complies" | A compliance matrix | The system cannot make a company compliant: legal basis, privacy officer and retention are organizational. Saying so is part of the message. |
| A page that lists what is *not* covered | Only the strengths | A privacy officer trusts a document that names its limits. It also keeps the pitch honest (access, correction and portability are not built; only the CPF mapping is erased). |
| A "claims to avoid" table | Leaving it implicit | The easiest mistakes in a conversation are "LGPD compliant" and "anonymous", and both are wrong for this system. |
| No invented numbers | A savings estimate | The project measures none. The page says not to quote figures it does not have. |

## Verification
- `mkdocs build --strict` passes, with every page in both languages; cross-page anchors checked in the built HTML.
- Article references checked against the LGPD text: 6 (principles), 7, 12, 13 §4, 15, 16, 18, 33, 37, 38, 39, 41, 46, 48 and 52.

## Files
`site/docs/business/{index,lgpd,scenarios,talking}.md` and their `.pt-BR.md`; `site/mkdocs.yml` (nav and translations); `README.md`.

## Next
Have a lawyer or the privacy officer review the LGPD page before it is used outside a study context.
