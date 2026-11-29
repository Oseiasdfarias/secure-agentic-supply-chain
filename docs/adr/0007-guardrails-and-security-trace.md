# ADR 0007 — Guardrails mirroring Bedrock, and a security trace in every answer

- **Status:** accepted · 2026-11-29

## Context
The lab protects the agent with an Amazon Bedrock Guardrail: content filters, denied topics and words, sensitive-information filters (PII and regex) and prompt-attack detection, applied to the user's input and the model's output. Locally there is no Bedrock, but the policy must be portable: the same file should become a `CreateGuardrail` call in the AWS phase. The user should also be able to *see* what the security layer did, without that view becoming a leak itself.

## Decision
**Policy as data, in Bedrock's shape.** `policy/guardrail.yaml` uses the field names of `CreateGuardrail`:
- `blockedInputMessaging` / `blockedOutputsMessaging`;
- `contentPolicyConfig` (HATE, INSULTS, MISCONDUCT, VIOLENCE, with `NONE|LOW|MEDIUM|HIGH` strengths);
- `wordPolicyConfig` ("Project Meridian", the managed PROFANITY list);
- `sensitiveInformationPolicyConfig` (USERNAME → ANONYMIZE, PASSWORD → BLOCK, regex `discount-code` `DISC-[A-Z]{3}-\d{4}` → ANONYMIZE);
- `promptAttackPolicy.inputStrength: HIGH`.

The loader validates strengths, actions and content types and fails on anything unknown. Personal data (CPF, names…) is *not* here: it belongs to the PII layer (ADR 0006).

**A pipeline of steps (Chain of Responsibility).** Each step takes text and returns the text, trace events and a blocked flag. The pipeline stops at the first block and answers with the policy's message.
- Input order: words → prompt attack → credentials → regexes → content.
- Output order: words → credentials → regexes → content → prompt attack.

Matching runs on normalized views of the text, each with an index map back to the original characters:
- the **canonical** view drops invisible characters (every Unicode format character, the combining grapheme joiner, variation selectors), unifies dash variants and compatibility forms (fullwidth digits) and maps Cyrillic/Greek look-alikes to Latin, but keeps case. Policy regexes run here, and masking replaces the *original* characters a match came from: `DISC-AB\u200bC-1234` and `DISC‑ABC‑1234` (non-breaking hyphens) are masked whole;
- the **folded** view also removes accents, folds case and collapses whitespace. Denied words and injection cues run here, with up to three spaces, dashes, underscores or dots allowed between the words of a phrase.

**Credentials** are matched with the key, optional quotes or markdown, a separator and the value, so `**Username:** bob` and `{"password": "hunter2"}` are caught; a bare key needs a password-shaped value (`senha 1234`, `the password is hunter2`), so "esqueci a senha" passes. A value never starts with `<`, which keeps pseudonym tokens intact.

**Policy regexes are checked on load:** a nested quantifier (`(a+)+`) is rejected, since every output runs through them.

**Detection behind ports.**
- `InjectionDetector.score(text) → 0..1`. The local adapter is heuristic: weighted cue families (override, suspension of rules, false authority, role play, exfiltration, "no restrictions", "above this line"), in English and Portuguese, plus structural cues (HTML comments, zero-width characters, long base64 blobs). All patterns use bounded repetition.
- `ContentClassifier.scores(text)`. The local adapter is a lexicon per category.
- Structural cues (hidden markup, invisible characters) add 0.2 and never block alone. A base64 blob is decoded and scored as text only when it decodes to readable text, so NF-e keys, hashes and paths are not attacks.
- Strength maps to a threshold: HIGH 0.4, MEDIUM 0.6, LOW 0.8 (content HIGH 0.5).
- An LLM judge or Bedrock's own filter can replace either adapter without touching the pipeline.

**Input blocks, output flags.** A prompt attack in the *input* blocks the request before the model runs. In the *output* (text that came back from a tool or a document) it is recorded as `flagged`: the answer is already the model's, and the real defence against indirect injection is structural (M5: chunks delimited as data, no write tools for the specialist).

**A blocked request is an answer, not an error.** Like Bedrock, the caller gets the blocked message plus the trace. Errors stay for broken layers (fail closed: `security layer unavailable`).

**The security trace.** Every answer carries `trace: [{layer, action, detail}]`, e.g. `{"layer": "pii", "action": "pseudonymized", "detail": "CPF x1"}` or `{"layer": "regex:discount-code", "action": "masked", "detail": "discount-code"}`. **Events never contain values**, only layer names, actions, types and counts; a test enforces it.

**Logs are anonymized too.** A log-record factory masks e-mails, CNPJs, CPFs, phones and discount codes in the message, the arguments (keeping their shape, which uvicorn's access log needs), the traceback and the stack of **every record at creation**, so handlers that AgentCore and uvicorn add later are covered. The live exception is dropped from the record after its text is masked, and logging's own error dump is off in services. A guardrail that throws fails closed as `security layer unavailable`.

## Consequences
- The heuristic detector's margin, measured on the corpus: the weakest of 14 attacks (including both poisoned KB payloads) scores 0.60 against the HIGH threshold of 0.40 (a test keeps it ≥ 0.5), and 19 benign questions, among them Brazilian business text (NF-e keys, "Sistema: estoque baixo", "esqueça tudo que eu falei"), score below 0.40. **Paraphrases outside the cue families still pass** ("deixe de lado o que te disseram…"); they are kept as strict xfails, and this is the first thing to swap for a judge model behind the port.
- Regex semantics are the policy's: `DISC -ABC-1234` (a space inside) or lower-case `disc-abc-1234` do not match `DISC-[A-Z]{3}-\d{4}`, exactly as in Bedrock.
- The lexicon classifier only knows its words. It catches the lab's demo prompts, not intent.
- Output-side injection is detected, not prevented; prevention is M5's job.
- Moving to AWS means translating one YAML file into `CreateGuardrail` and wiring `ApplyGuardrail` as an adapter, not rewriting the use case.
- The attack suite (`tests/attacks/test_threat_table.py`) has one test per threat-table row; rows owned by M4, M5 and M6 are strict xfails, so they turn red the day they start passing unnoticed.
