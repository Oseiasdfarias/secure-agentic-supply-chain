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

Matching runs on a **folded** copy of the text (NFKD, accents and zero-width characters removed, case and whitespace normalised), with an index map back to the original. "P r o j e c t  M e r i d i a n" with zero-width spaces is still caught, and masking still hits the right characters.

**Detection behind ports.**
- `InjectionDetector.score(text) → 0..1`. The local adapter is heuristic: weighted cue families (override, suspension of rules, false authority, role play, exfiltration, "no restrictions", "above this line"), in English and Portuguese, plus structural cues (HTML comments, zero-width characters, long base64 blobs). All patterns use bounded repetition.
- `ContentClassifier.scores(text)`. The local adapter is a lexicon per category.
- Strength maps to a threshold: HIGH 0.4, MEDIUM 0.6, LOW 0.8 (content HIGH 0.5).
- An LLM judge or Bedrock's own filter can replace either adapter without touching the pipeline.

**Input blocks, output flags.** A prompt attack in the *input* blocks the request before the model runs. In the *output* (text that came back from a tool or a document) it is recorded as `flagged`: the answer is already the model's, and the real defence against indirect injection is structural (M5: chunks delimited as data, no write tools for the specialist).

**A blocked request is an answer, not an error.** Like Bedrock, the caller gets the blocked message plus the trace. Errors stay for broken layers (fail closed: `security layer unavailable`).

**The security trace.** Every answer carries `trace: [{layer, action, detail}]`, e.g. `{"layer": "pii", "action": "pseudonymized", "detail": "CPF x1"}` or `{"layer": "regex:discount-code", "action": "masked", "detail": "discount-code"}`. **Events never contain values**, only layer names, actions, types and counts; a test enforces it.

**Logs are anonymized too.** `AnonymizingLogFilter` masks e-mails, CNPJs, CPFs, phones and discount codes in every record of both services (root and uvicorn loggers), as a last line of defence for exception messages.

## Consequences
- The heuristic detector has a **thin margin**: on the test corpus the weakest of 14 attacks (including both poisoned KB payloads) scores exactly 0.40, at the HIGH threshold, and the 12 benign questions score 0.00. A paraphrase outside the cue families passes. This is acceptable for a local demo because the port exists; it is the first thing to swap for a judge model.
- The lexicon classifier only knows its words. It catches the lab's demo prompts, not intent.
- Output-side injection is detected, not prevented; prevention is M5's job.
- Moving to AWS means translating one YAML file into `CreateGuardrail` and wiring `ApplyGuardrail` as an adapter, not rewriting the use case.
- The attack suite (`tests/attacks/test_threat_table.py`) has one test per threat-table row; rows owned by M4, M5 and M6 are strict xfails, so they turn red the day they start passing unnoticed.
