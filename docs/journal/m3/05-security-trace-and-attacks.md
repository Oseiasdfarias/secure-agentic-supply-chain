# M3 · 05 — Security trace, anonymized logs and the attack suite

- **Date:** 2026-11-29
- **Commits:** `6ff8ee5..45ddf8a`
- **Lab challenge:** A (+ extension)

## Context
The guardrails existed as a library. They had to sit around the agent call, and the user had to see what they did, without the explanation leaking what was protected.

## What was built
- `AnswerQuestion` flow: authorize → validate → **input guardrail** → pseudonymize → agent → **output guardrail** → re-pseudonymize residual PII in the reply.
- `Answer(text, trace)`; the AgentCore payload is `{"result": …, "trace": [{layer, action, detail}]}`.
- `AnonymizingLogFilter`, installed on the root and uvicorn loggers of both services.
- `tests/attacks/test_threat_table.py`: one test per threat-table row.

## How it works
```json
{"result": "O pedido ORD-… está em trânsito para <PERSON_1>.",
 "trace": [{"layer": "pii", "action": "pseudonymized", "detail": "CPF x1"},
           {"layer": "regex:discount-code", "action": "masked", "detail": "discount-code"}]}
```
A blocked input never calls the model; its answer is the policy message with the trace.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Blocked = normal answer + trace | Raise an error | Bedrock behaviour; the UI can explain the block |
| Trace holds types and counts only | Include the matched text | The trace is shown to users and logged |
| Re-pseudonymize the model's reply | Trust the model | Anything it echoes or invents is caught before leaving |
| Later-milestone threats as strict xfails | Skip them, or leave them out | Visible gaps that fail loudly once they start passing |

## Problems and fixes
- The 3B local model sometimes gave a different stock number in the end-to-end test: the test retries once (nondeterminism, not a security property).
- The log filter had to be idempotent: installing twice must not mask twice or add two filters.

## Verification
- Unit: `test_blocked_input_never_reaches_the_agent`, `test_output_guardrail_on_agent_reply`, `test_trace_never_contains_values`.
- Attacks: `tests/attacks` → 11 passed, 3 xfailed (M4 memory, M5 RAG, M6 network).
- Integration (real Keycloak, Valkey, gateway, Ollama): CPF flow shows `{"pii","pseudonymized","CPF x1"}`; injection blocked end to end; no `DISC-` code in any reply.
- `make check` → 314 passed, 3 xfailed.

## Files
- `services/orchestrator/src/supplychain/orchestrator/application/use_cases.py` — the flow.
- `services/orchestrator/src/supplychain/orchestrator/adapters/agentcore_app.py` — payload and error mapping.
- `packages/security/src/supplychain/security/logging_filter.py` — log anonymizer.
- `tests/attacks/test_threat_table.py` — threat table as tests.

## For the docs site
Render the threat table with live status from the attack suite (pass / pending milestone). Show the trace as chips under each chat answer, the preview of M7's UI.

## Next
M4: memory that stores only pseudonymized events, which turns the first xfail green.

## Review fix pass
An independent review of M3b (no Critical, seven Important) found that the controls were weaker than the tests suggested. Each fix began with a failing test.
- **Logs:** the anonymizer was attached to handlers that existed at start-up, but AgentCore and uvicorn add theirs later. It is now a log-record factory, so every record is masked when it is created. The arguments keep their shape, which uvicorn's access log needs. The traceback is masked and the live exception is dropped. A test builds the real app plus `uvicorn.Config` and logs through each framework logger.
- **Credentials:** `**Username:** bob` and `{"password": "hunter2"}` slipped through, which are the shapes LLMs and tools actually produce. The patterns now allow quotes and markdown, and prose forms such as "the password is …", while pseudonym tokens stay intact.
- **Masking through the index map:** the ADR said masking used it, but the code didn't. Regexes now run on a canonical view (no invisible characters, unified dashes and digits) and replace the original characters.
- **Unicode:** every format character, variation selectors, a small table of Cyrillic and Greek look-alikes, and dash/underscore/dot separators between words.
- **False positives:** NF-e keys, hashes and paths no longer count as base64 attacks. A blob is decoded and scored as text. "Sistema: estoque baixo" and "esqueça tudo que eu falei" pass. The weakest attack now scores 0.60 instead of 0.40, and a test keeps the margin.
- A guardrail that throws fails closed as `security layer unavailable`. Policy regexes with nested quantifiers are rejected on load.
- **Known gap:** paraphrased injections stay visible as strict xfails.
