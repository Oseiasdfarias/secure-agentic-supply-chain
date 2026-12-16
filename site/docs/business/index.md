# The business problem

**Written for:** product owners, operations leads, compliance and privacy officers, and executives who need to decide whether an AI assistant may touch operational data. The technical pages explain how the system works; these pages explain why it exists and what it lets a company do.

## The situation

A distribution or manufacturing company asks the same questions all day:

- *Which orders does this customer have open?*
- *Which products need to be reordered first?*
- *What is the procedure for inspecting a late shipment?*

Today the answers sit behind spreadsheets, a BI queue or a colleague who knows where to look. An AI assistant can answer in seconds, in plain language. That is the value.

## Why companies hesitate

The data that makes the assistant useful is the same data the LGPD protects. Orders, drivers and customers carry CPF, CNH, vehicle plates, phones and addresses. Putting a language model in front of that data opens five new ways to get it wrong:

| Risk | What it looks like in practice | LGPD angle |
|---|---|---|
| **Data sent to a model provider** | A customer's CPF is typed into a question and travels to an external API, possibly abroad. | Sharing and international transfer (Art. 33); necessity (Art. 6, III). |
| **Copies nobody tracks** | The same CPF ends up in logs, in the assistant's memory and in traces, long after the purpose is over. | Purpose and end of processing (Art. 6, I; Art. 15). |
| **The assistant does more than it should** | A read-only analyst gets the assistant to place a reorder, or to show a value it should not. | Security and prevention (Art. 6, VII and VIII; Art. 46). |
| **Being tricked** | A user, or a poisoned document in the knowledge base, tells the assistant to ignore its rules and leak data. | Security (Art. 46). |
| **A deletion request with no answer** | A customer asks to be erased and nobody can say where their data went. | Data subject rights (Art. 18, VI). |

The usual reactions are to **forbid** the assistant (the value is lost) or to **trust the prompt** ("we told it not to leak"), which is not a control. Neither answers the question a privacy officer will ask: *can you show me?*

## The approach

The project treats privacy as architecture, so the assistant is useful without being trusted with personal data.

{{diagram:context}}

| Instead of | The system does | Why it matters to the business |
|---|---|---|
| Sending real data to the model | Replaces each personal value with a stable pseudonym such as `<CPF_1>` before the model sees anything | The model can still reason about "the same customer" without knowing who it is. |
| Trusting the model with actions | Checks the caller's permission on every tool, with the asker's own token | The assistant can never do more than the person using it. |
| Letting anyone see real values | Makes revealing a value a supervisor's button, audited and rate-limited | A person decides, never the model, and every reveal leaves a record. |
| Hoping logs and memory are clean | Pseudonymizes at the source, so logs and memory only ever hold tokens | Fewer places to search when a customer asks for deletion. |
| Waiting for data to expire | Erases a customer on request, in one audited call | There is an answer to Art. 18, VI that is not "wait 30 days". |
| Assuming the network is safe | Gives the agents no route to the internet except one allowlisted proxy | A manipulated agent cannot send data out. |

## What the business gets

- **Speed without exposure:** operations questions answered in seconds, with personal data kept inside the trusted zone.
- **A defensible answer for the privacy officer:** each control maps to a requirement and has a test that attacks it ([LGPD in practice](lgpd.md)).
- **A deletion process:** a documented path from a customer's request to an audited result ([scenarios](scenarios.md)).
- **A way to explain it:** the same facts, in business language, for each audience ([talking about it](talking.md)).

## What it is not

!!! warning "A study project with synthetic data"
    All personal data here is fictitious, generated with valid check digits. The system **supports** LGPD compliance; it does not make an organization compliant on its own, and nothing on these pages is legal advice. The legal basis for each processing, the privacy officer, the impact report and the retention policy are decisions for the company and its lawyers ([what stays with you](lgpd.md#what-stays-with-your-organization)).
