# The business case

How to talk about the project to someone who owns a budget, a risk register or a DPO role. Every figure comes from the [numbers page](numbers.md). The rest are explicit assumptions you should adapt to the company in front of you.

## What it is for

A supply-chain team spends hours a week looking up stock, order status, supplier quality and procedures across systems and documents. The assistant answers those questions in natural language, with the same access the person already has. The value comes from three things:

- **Time.** Lookups that took minutes across screens become one question.
- **Consistency.** Answers about procedures come from the current documents, not from memory.
- **Control.** Reorders are prepared by the assistant and approved by a person, with an audit trail.

## What it costs

| Item | Local (development) | AWS (estimate) |
|---|---|---|
| Fixed infrastructure | a laptop | about $100/month for 7 VPC interface endpoints in 2 AZs, plus near-zero Cognito, ECR and guardrail at demo volume |
| Per question | electricity; 18 s p50 on CPU | model tokens + ApplyGuardrail text units + AgentCore runtime seconds, all per use |
| Cost visibility | per persona and per model, from the gateway's usage log | the same report, or Bedrock invocation logs |
| Upper bound per question | 12,000 tokens, 8 tool calls, 300 s | the same budget, plus account quotas |

**The ceiling is the selling point.** Every question has a hard budget, so a runaway agent cannot turn into an invoice.

## The risk it avoids

| Risk | Without the controls | With them | Proof |
|---|---|---|---|
| Personal data sent to a model abroad (LGPD international transfer) | Every prompt carries CPFs and names | The model sees actor-scoped tokens; confidential conversations are routed to a local model and refused at the proxy otherwise | privacy check 1.0; attack 7.2 → 403 |
| A manipulated agent places an order | One injection away | The model can only request; a person with the approve scope completes it | attack test 9 |
| Data exfiltration by the agent | Any URL is reachable | No route out; two allowlisted destinations; DNS closed | network policy tests + live probes |
| A wrong answer from a poisoned document | The document is trusted | Screened at ingestion and at retrieval; quarantined; read-only specialist | retrieval leaks 0 |
| An erasure request that cannot be honoured | Copies everywhere | One link deleted; every copy orphaned; memory and vectors purged | ADR 0012, 0024 |
| A silent quality regression | Nobody notices | Eval gates fail the build on any new failing case | `make eval-check` |

## How to estimate the return (a template, not a claim)

With the company's own numbers:

- **Time saved:** (lookups per person per day) × (minutes saved per lookup) × (people) × (loaded cost per hour).
- **Model cost:** (questions per day) × (average tokens per question, from the gateway report) × (price per token).
- **Risk avoided:** the probability of an incident × its cost (ANPD sanctions under LGPD art. 52 go up to 2% of revenue, capped at R$50 million per infraction, plus the response cost).

Present the risk row as "this is what the controls make unlikely, and how we test it", not as a number you cannot defend.

## The 60-second version for a business audience

"It's an assistant for the supply-chain team that answers with the same permissions the person has. It never sends a customer's personal data to the model: it sends codes, and only our systems can turn a code back into a name. It can prepare a reorder but cannot place one; a supervisor approves it. Every question has a spending ceiling, every answer is checked before anyone sees it, and we test all of this on every change. Moving it to AWS is configuration plus two components; the security rules are written once and enforced in both places."
