# M1 · 01 — Tools gateway: the MCP server over the supply-chain data

- **Date:** 2026-11-29
- **Commits:** `c1721aa..9f32c8f`
- **Lab challenge:** C (AgentCore Gateway / MCP tool routing)

## Context
In the lab, the AgentCore Gateway turned Lambda functions into MCP tools named `<target>___<tool>`. Challenge C was adding the quality target. Here, the gateway is a local service: the same tools, the same naming, over the synthetic JSONL data.

## What was built
- **Domain entities** (in `supplychain.domain`): `Supplier`, `InventoryItem` (`needs_reorder`), `Order`/`OrderItem` (`total_units`), `Inspection`, and the `Sku` value object. Each one validates its own invariants: rating 1–5, stock ≥ 0, qty ≥ 1, an order needs items, defect rate in [0, 1].
- `services/tools-gateway`, in Clean Architecture layers:
  - `application/`:
    - repository **ports** (Protocols);
    - **eight use cases**, one per tool;
    - **views** with data minimisation;
    - errors.
  - `adapters/jsonl.py`: repositories that load and validate the JSONL through the domain constructors.
  - `adapters/mcp_server.py`: an `MCPServer` (MCP Python SDK 2.x) with 8 tools: `inventory___get_item`, `inventory___list_low_stock`, `suppliers___get_supplier`, `suppliers___list_suppliers`, `orders___get_order_status`, `orders___list_orders_by_status`, `quality___get_inspections` and `quality___supplier_quality_summary`.
  - `main.py`: the composition root (settings → repositories → use cases → server → ASGI app). `make run-tools` serves streamable HTTP at `/mcp`.

## How it works
1. A tool call reaches `mcp_server.py`, which calls the use case inside `_safe()`.
2. The use case validates input:
   - ids are checked by pattern, and SKUs through `Sku.parse`;
   - `limit` is clamped to 1–50;
   - unknown statuses list the valid ones.
3. It asks the repository port and maps entities to views.
4. A `ToolError` (not found or invalid input) becomes `{"error": "..."}`, so the agent sees a clear message and the MCP session survives.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| `<target>___<tool>` names | Plain names | Same as AgentCore Gateway (ADR 0004). The prompt routes by prefix. |
| Views with no personal data | Return entities / everything | M3 isn't here yet and OpenAI is selectable (ADR 0004). |
| One use-case class per tool | One service class with 8 methods | Small, single-purpose units, each with its own test. |
| Repository ports + in-memory fakes + JSONL | Read JSONL inside use cases | The use cases don't know where data lives. DynamoDB arrives in the AWS phase with no use-case changes. |
| Fake/real **contract test** | Test only the fakes | The same assertions run on both, so the fake can't lie. |
| Extra import-linter contract: the application imports no framework (mcp, starlette, pydantic) | Layers contract only | Makes the hexagonal boundary executable. |

## Problems and fixes
- **MCP Python SDK 2.x renamed `FastMCP` to `MCPServer`.** A spike confirmed the new API before planning, avoiding a plan built on v1 knowledge.
- **`--import-mode=importlib` does not put test folders on `sys.path`.** Each service's `tests/` is listed in the pytest `pythonpath`, with uniquely named helpers (`gateway_fakes.py`).
- **A smoke-test port collided** with another local program. Tests and smoke runs now always ask the OS for a free port.

## Verification
- Unit tests:
  - each use case;
  - input validation (`'; DROP`, empty, bad ids, unknown status);
  - limits clamped;
  - not found;
  - views have no personal fields.
- The contract test runs on in-memory and JSONL.
- MCP tests:
  - exactly 8 tools, each with a ≥ 40-character description;
  - unknown ids give an error result;
  - **`test_no_tool_output_contains_personal_data`** calls every tool and scans the output for every CPF, CNH, plate, email, phone, name and address in the dataset.
- Smoke test: a real server on a free port; an MCP client over HTTP listed 8 tools and called one.

## For the docs site
- Show a tool's description next to the request the agent makes. Descriptions are prompts.
- "Data minimisation before pseudonymization": the views and the leak-scan test.

## Next
The orchestrator that uses these tools (entry 02).

**For M2 (Docker):** `streamable_http_app(host=...)` ties DNS-rebinding protection to the bind host. Protection is on only for `127.0.0.1`/`localhost`. That gives two failure modes:
- binding `0.0.0.0` in a container disables Host/Origin checks;
- keeping `127.0.0.1` rejects `http://tools-gateway:8001/mcp`.

M2 must pass explicit `TransportSecuritySettings(allowed_hosts=[...])`, kept separate from the bind address, and record the choice in its ADR.
