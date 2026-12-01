# LGPD in practice

**Written for:** privacy officers (encarregados), legal and compliance teams, and anyone who has to answer "is this allowed?". It maps what the law asks for to what the system does and where you can check it.

!!! warning "Not legal advice"
    The LGPD (Lei 13.709/2018) sets outcomes, not technologies. This page shows which controls **support** each requirement. Whether a given use is lawful depends on the legal basis, the purpose and the context, which only the controller and its lawyers can assess.

## Why it matters commercially

Besides the duty to protect people, the law provides sanctions, including fines of up to 2% of a company's revenue in Brazil, capped at R$ 50 million per infraction (Art. 52). A single deletion request that cannot be answered, or a leak through a model provider, is a concrete cost, not a theoretical one.

## What the law asks and what the system does

| Requirement | What the business needs | What the system does | Where to check |
|---|---|---|---|
| **Necessity** (Art. 6, III) | Process only what the purpose needs. | The model never receives personal data. Tools return only the fields a question needs. Documents are masked before they are indexed. | [Security](../security.md), ADR 0004 |
| **Security** (Art. 6, VII; Art. 46) | Technical measures against unauthorized access and leaks. | Guardrails on every input and output, a scope per tool, an encrypted vault with a separate access account per service, containers with no route out. | [Security](../security.md) |
| **Prevention and privacy by design** (Art. 6, VIII; Art. 46, §2) | Protect from the design stage, not after an incident. | Pseudonymization happens before the model. Every threat in the table has an automated attack test. | [Threat model](../security.md#threat-model) |
| **Accountability** (Art. 6, X; Art. 37) | Show what was done, and keep records of the processing. | Every reveal and every erasure is audited: who, what kind of data, when. Never the value. Each answer has a security trace. | [Audit trail](../security.md#the-audit-trail-after-an-erasure) |
| **Purpose and end of processing** (Art. 6, I; Art. 15) | Do not keep data after its purpose ends. | Each pseudonym expires with the memory that can refer to it (30 days). After that, nothing can reverse it. | [Pseudonymization](../security.md#pseudonymization-not-just-masking) |
| **Erasure on request** (Art. 18, VI) | Delete a customer's data when they ask, within the limits of Art. 16. | One audited call removes the customer's mapping for every actor and makes the assistant's memory forget it. A receipt goes back to the customer. | [Scenario 3](scenarios.md#3-a-customer-asks-to-be-deleted) |
| **International transfer** (Art. 33) | Know when data leaves Brazil and on what basis. | The default model runs on your own machine. With a hosted model, only pseudonyms leave, and the demo is limited to synthetic data. | [Run locally](../run-locally.md) |
| **Anonymization vs pseudonymization** (Art. 12; Art. 13, §4) | Do not call data anonymous when it can be reversed. | The documentation says plainly that pseudonymized data is still personal data. Expiry *supports* anonymization but does not prove it. | [Pseudonymization](../security.md#pseudonymization-not-just-masking) |

## What the system does not cover

Being clear about limits is part of being trustworthy.

- **Other data subject rights.** Confirmation and access (Art. 18, I and II), correction (III) and portability (V) are not built. The supervisor can see a value, but there is no export for the customer.
- **Only the CPF mapping is erased.** The same person's name, phone or e-mail tokens expire with their TTL. A full erasure needs a lookup in the system of record ([decisions](../decisions.md)).
- **The system of record is out of scope.** The ERP or CRM that holds the original data has to be handled by your own process.
- **Incident communication** (Art. 48) is an organizational process. The audit trail and the closed network help an investigation and limit the damage, but they do not replace it.
- **Logs keep orphaned tokens.** After an erasure they point to no one, so they are left alone on purpose.

## What stays with your organization

| Item | Why the system cannot decide it |
|---|---|
| **Legal basis for each processing** (Art. 7) | It depends on the business purpose and the relationship with the customer. |
| **Privacy officer** (Art. 41) | A person with a name and a channel, published by the controller. |
| **Impact report, RIPD** (Art. 38) | A risk assessment of your own use, which can use this documentation as input. |
| **Records of processing** (Art. 37) | The register covers the whole company, not one tool. |
| **Retention policy and Art. 16 exceptions** | Some data must be kept for legal or tax duties, and only you know which. |
| **How a request is received and verified** | Someone must check that the person asking is the data subject before a supervisor erases anything. |
| **Contracts with model providers** (Art. 33, Art. 39) | Operators and transfers need clauses and, sometimes, safeguards. |

## Where the system chooses privacy over convenience

These trade-offs are deliberate, and worth stating to the business before they surprise anyone.

- The assistant sees `<CPF_1>`, not "Mr. Silva", so it cannot greet a customer by name.
- Showing a real value is a manual step for a supervisor, not an automatic one.
- A turn flagged as an attack is not stored in memory.
- A small local model is slower and less capable than a large hosted one. The hosted option exists, with pseudonymization still in place.
