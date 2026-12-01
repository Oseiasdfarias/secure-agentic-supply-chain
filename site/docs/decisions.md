---
hide:
  - navigation
---

# Decisions and limitations

## Key decisions

| Decision | Instead of | Why |
|---|---|---|
| **Local first, AgentCore-ready** | Building on AWS directly | Everything can be run, tested and attacked on a laptop at no cost, while the code keeps the AWS contracts. |
| **Open-source stand-ins that behave like the AWS services** | Mocks | Keycloak issues real OAuth2 tokens; OpenSearch uses the knowledge base's real index mapping; the memory store has AgentCore Memory's shape. Moving to AWS is configuration plus a few adapters. |
| **Pseudonymize, don't just mask** | Replacing personal data with `<CPF>` | The model can still reason about "the same customer", and the tools can still query by CPF, while the model never sees it. |
| **Tokens scoped to the actor** | Tokens per request or global | Memory spans sessions, so the same person needs the same token for that actor, and different actors must not share tokens. |
| **Forward the caller's token** | A service account for the agents | The model can never do more than the person asking. Scopes are enforced where each tool runs. |
| **Reveal as a human action** | A de-pseudonymize tool for the model | A model must never decide to expose personal data. |
| **Erase the mapping and the memory, not the logs** | Rewriting logs and traces too | Memory is where a token still groups what was said about a person, so it is cleaned first, then the mapping is deleted. Logs only hold tokens, and one atomic delete orphans every copy, including the ones nobody knows about. |
| **Guardrail policy in Bedrock's field names** | A custom format | The same policy becomes a `CreateGuardrail` request on AWS. |
| **The specialist has one read-only tool** | Giving it the business tools | A document that slips past the guardrail can change words, never actions. |
| **Mask personal data at ingestion** | Pseudonymize at answer time | The knowledge base answers about procedures and has no reason to hold anyone's identifiers. |
| **Memory degrades, security fails closed** | Failing closed on memory errors too | Memory holds only pseudonyms and is a convenience. A guardrail or vault error stops the request. |
| **No route out plus one proxy** | Trusting the code not to call out | A manipulated agent's way out must be closed by the network, not by the prompt. |
| **Clean Architecture enforced in CI** | Conventions only | The security logic stays testable without frameworks, and the AWS adapters plug into existing interfaces. |

## Known limitations

!!! warning "Heuristic prompt-attack detection"
    The detector catches known cue families (in Portuguese and English, encoded and hidden variants), but a creative **paraphrase** gets through. The tests record these as expected failures. The detector sits behind an interface, so a judge model or Bedrock Guardrails' prompt-attack filter can take its place. Meanwhile, the structural defences carry the weight: pseudonyms everywhere, delimited data, a read-only specialist, per-tool scopes and no route out.

- **Statistical name detection over-masks and under-masks.** Some capitalised Portuguese words are tagged as people (a reply shows `<PERSON_2>` where it said "Pedido"), and an unusual name may be missed. Brazilian identifiers are reliable because their check digits are validated.
- **Small local model.** A 3-billion-parameter model on a CPU is slow and sometimes answers without calling a tool. The integration tests allow one retry. A larger hosted model works better and needs no code change.
- **Retrieval is pure vector search.** There is no keyword or hybrid ranking and no reranker. That's enough for a few documents, less so for a large corpus.
- **Panel sessions live in memory,** and the personas are chosen, not logged in. A production deployment would use a session store and real user sign-in (Cognito user pools) on top of the persona clients.
- **The host firewall rule** that blocks containers from services on the host's addresses needs root and doesn't survive a reboot.
- **Erasure covers the CPF mapping only.** The same person's name, phone or e-mail tokens expire with their TTL. Erasing a whole subject needs a lookup in the system of record.
- **Logs keep orphaned tokens, and audit events have no retention period yet.** An erased token in a log points at nothing, so it is left alone on purpose. The audit lines carry no customer reference today, so the retention question is still open.
- **The AWS deployment is designed but not provisioned.** Four adapters (Bedrock models, AgentCore Memory, Bedrock `Retrieve`, `ApplyGuardrail`) still have to be written.

## Roadmap

- A judge model behind the prompt-attack interface, and a held-out set of paraphrased attacks to measure it.
- A retention period for audit events, with any customer reference in them pseudonymized from the start.
- The four AWS adapters, and CDK or Terraform for the deployment described here.
- Hybrid retrieval (keyword and vector) with a reranker.
- Real user sign-in in the panel, mapped to personas by group.
