# Talking about it

**Written for:** the person who has to explain this project to a non-technical audience: a manager, a customer, a recruiter, a privacy officer. It gives you the pitch at three lengths, a glossary from technical to business language, the questions to expect and the claims to avoid.

## The pitch

**In ten seconds.** "An AI assistant for supply-chain operations that answers questions about orders and suppliers without the AI ever seeing anyone's personal data."

**In thirty seconds.** "Operations teams want to ask an AI about orders, drivers and customers, but that data is protected by the LGPD. I built an assistant where personal data is swapped for stable codes before the AI sees it, every action is checked against the person's permissions, and a customer can be deleted on request with a receipt. It is a study project on synthetic data, and every control has a test that attacks it."

**In two minutes.** Use four beats:

1. **The problem.** The value of AI is in operational data, and operational data is personal data.
2. **The approach.** Privacy is part of the architecture, not a promise in a prompt. The model works on pseudonyms, real values sit in one vault, and showing one is a supervisor's decision.
3. **The proof.** Each risk has an automated attack test, deletion works end to end, and the audit trail never records the value.
4. **The limits.** Synthetic data, one data subject right fully built, and organizational duties that stay with the company.

## From technical to business language

| Technical term | In business terms | A sentence you can use |
|---|---|---|
| **Pseudonymization** | Swapping a person's data for a code that only a controlled system can reverse. | "The AI sees customer-one, not the customer." |
| **Vault** | The one protected place where the real values live. | "Real data sits in one place with an owner, not copied everywhere." |
| **HMAC lookup** | A fingerprint used to find a record without storing the value in readable form. | "We can find a customer to delete them without keeping their CPF in plain sight." |
| **Guardrail** | A rule check on what goes into and out of the AI. | "A checkpoint that stops attacks and leaks in both directions." |
| **Prompt injection** | Tricking the AI with text that tells it to break its rules. | "A user, or a document, saying 'ignore your instructions'." |
| **Least privilege / scopes** | Each person and each tool gets only the permissions it needs. | "The AI can never do more than the person asking." |
| **Token (OAuth)** | A digital badge saying who you are and what you may do. | "The assistant carries the asker's badge, not its own." |
| **MCP tool** | A business function the AI is allowed to call, such as checking stock. | "The only actions the assistant can take, each with its own permission." |
| **RAG / knowledge base** | The AI answering from your own documents. | "Answers from your procedures, not from its imagination." |
| **Memory with TTL** | What the assistant remembers between sessions, with an expiry date. | "It remembers preferences for 30 days, with no personal data inside." |
| **Egress proxy / no route out** | The agents cannot reach the internet except through one controlled door. | "Even a hacked agent has nowhere to send the data." |
| **Audit trail** | A record of who did what and when, without the sensitive value. | "We can show who revealed a CPF, and the log does not contain the CPF." |
| **Human in the loop** | A person makes the sensitive decision. | "Revealing a value is a button for a supervisor, never the AI's choice." |
| **Fail closed** | If a safety check breaks, the request stops. | "If the checkpoint is down, nothing goes through." |
| **Orphaned token** | A leftover code that no longer points to anyone. | "After deletion, old codes in logs mean nothing." |

## Questions to expect

**An executive or finance lead**

- *What does this save or avoid?* It lets the company use AI on operational data without the exposure that made legal block it. Do not quote figures this project does not measure.
- *Can we use a bigger model?* Yes, by configuration, with pseudonymization still in place. The transfer question needs legal review.

**The privacy officer or legal**

- *Is this LGPD compliant?* Say: "it supports compliance, and here is what each control maps to." Never say "compliant" for the whole company. See [LGPD in practice](lgpd.md).
- *Is pseudonymized data anonymous?* No. It is still personal data while it can be reversed. Expiry supports anonymization but does not prove it.
- *What about deletion?* One audited call, for the CPF, in any format. It removes the mapping and the assistant's memory. The system of record and other identifiers are separate.
- *Who can see a CPF?* Only a supervisor, by an explicit action that is logged without the value.

**Security**

- *Can the AI be tricked into leaking?* Known attacks are blocked by heuristics, and paraphrases by a small judge model in a cascade (recall 0.95 on the whole test set and 0.83 on the hold-out, with three attacks still passing). The structural defenses limit the damage of what gets through: pseudonyms, scopes, a read-only specialist, no route out. Name the limit before they find it.
- *What if the model provider is breached?* The provider only ever holds pseudonyms.

**Operations**

- *Does it slow people down?* A small local model can take seconds to a couple of minutes per answer. A larger hosted model is faster.
- *Can it place orders?* Only with a supervisor's permission, because a reorder needs a write scope.

## Claims to avoid

| Avoid | Say instead |
|---|---|
| "It is LGPD compliant." | "It supports LGPD compliance. These are the controls, and these are the duties that stay with the company." |
| "The data is anonymous." | "The data is pseudonymized. It is still personal data while it can be reversed." |
| "The AI cannot leak data." | "The AI never receives personal data, and attacks are tested. Here is what the tests do not cover." |
| "It is ready for production." | "It is a study project on synthetic data. The AWS side is code: the Bedrock model and guardrail adapters are tested offline and the network is Terraform; two adapters are still to be written." |
| "Deletion is complete." | "Deletion covers the CPF mapping and the assistant's memory. The system of record is handled separately." |

## Where to go next

- [The business problem](index.md) for the story and the five risks.
- [LGPD in practice](lgpd.md) for the mapping to the law.
- [Scenarios](scenarios.md) for concrete situations.
- [Decisions and limitations](../decisions.md) for the honest list of what is missing.
