# ADR 0004 — MCP tool naming and data minimisation before the PII layer

- **Status:** accepted · 2026-11-29

## Context
M1 exposes the business data to an LLM through MCP tools. The PII layer (pseudonymization, guardrails) only arrives in M3. Yet `LLM_PROVIDER=openai` is already selectable, and the design's anti-goal says no personal data in clear may reach an external LLM provider.

## Decision
1. **Tool names follow the AgentCore Gateway convention** `<target>___<tool>`, e.g. `inventory___get_item` or `quality___supplier_quality_summary`. The local gateway therefore looks to the agent exactly like the AWS one, and the system prompt can route by prefix.
2. **Data minimisation by design.** Tools return *views* (`ItemView`, `SupplierView`, `OrderView`, `InspectionView`, `QualitySummary`) that carry only business fields:
   - orders carry `customer_id`/`driver_id`, never names, CPF, CNH, plates, addresses, phones or notes;
   - suppliers carry the company (name, city, state, rating), never the contact person or the CNPJ;
   - inspections never carry the inspector's name.
3. **Two tests enforce it:**
   - a static check that no view has a personal field;
   - a dynamic scan that calls every tool and searches the output for every personal value in the dataset.

## Consequences
- M1 can demo with OpenAI without any **tool output** exposing personal data (see the known gaps below for what is not covered).
- Questions that genuinely need a person ("who is the driver of O0042?") cannot be answered until M3. There, the tools gateway will return **pseudonyms** (`<PESSOA_1>`) resolved through the vault, and a supervisor can reveal the real value.
- Errors **raised by our use cases** never echo input values.
- **Known gap 1: argument-type errors.** When the model sends an argument of the wrong type (e.g. text for `limit`), the MCP SDK's pydantic validation error *does* repeat the received value back to the model and into the gateway logs. The value came from the model, so nothing new leaks today. M3's PII layer must still sanitise tool error results, so this path cannot bypass pseudonymization.
- **Known gap 2: the user's prompt.** Tool *outputs* carry no personal data, but whatever the **user types** reaches the configured LLM as-is until M3's input guardrail and pseudonymization. With `LLM_PROVIDER=openai`, users must not type real personal data before M3.
- **Known gap 3: company names.** Supplier names are company names, but a Brazilian *empresário individual* (EI) trades under the owner's name. In real data, `SupplierView.name` can be personal data. M3's name detector must cover it.
