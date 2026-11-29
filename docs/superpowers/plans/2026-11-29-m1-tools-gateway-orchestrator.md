# M1: Tools Gateway (MCP) + Minimal Orchestrator — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local MCP tools gateway serving inventory, suppliers, quality and orders tools over the synthetic data, and an AgentCore-compatible orchestrator that answers questions by calling those tools, with the LLM switchable between Ollama and OpenAI. This mirrors lab challenge C.

**Architecture:** Two new workspace members, each Clean Architecture (`application ← adapters ← main.py`), plus new domain entities.
- **tools-gateway:** use cases over Repository ports. Its adapters are JSONL repositories (outbound) and an MCP server (inbound, `MCPServer` from `mcp` 2.x, streamable HTTP at `/mcp`).
- **orchestrator:** an `AnswerQuestion` use case over a `ChatAgent` port. Its adapters are a Strands agent with MCP tools and a model factory (outbound), and a `BedrockAgentCoreApp` (inbound, `/invocations` and `/ping` on port 8080).

**Tech Stack:**
- `mcp` 2.3 (`MCPServer`, renamed from FastMCP in v2);
- `strands-agents` 1.68 (`Agent`, `MCPClient(url=...)`, `OllamaModel`, `OpenAIModel`);
- `bedrock-agentcore` 1.28 (`BedrockAgentCoreApp`);
- `pydantic-settings`, `uvicorn`, `starlette` TestClient.

A spike verified Strands, the MCP 2.x server and `qwen2.5:3b` end to end (tool discovered, called, and answer correct).

**Spec:** `docs/design.md` §5.1–5.2, §5.6, §10 (M1); `docs/superpowers/specs/2026-11-29-engineering-architecture-design.md` §6–9, §7.1.

## Global Constraints
- **MCP tool names use the AgentCore Gateway convention `<target>___<tool>`** (three underscores), e.g. `inventory___get_item`.
- **Data minimisation (M1 has no PII layer yet):** tool outputs contain **no personal data**. That means no CPF, CNH, plate, person names, emails, phones, addresses, or order `notes` (which carry the M3 guardrail strings). Orders expose `customer_id`/`driver_id` only. Suppliers expose company data (id, name, city, uf, rating), never the contact person.

  This keeps the anti-goal "no PII to an external LLM" true while OpenAI is selectable, before M3 exists.
- **Config only via env vars, in `main.py`:**
  - orchestrator: `LLM_PROVIDER` (`ollama`|`openai`), `OLLAMA_BASE_URL` (default `http://localhost:11434`), `OLLAMA_MODEL` (default `qwen2.5:3b`), `OPENAI_API_KEY`, `OPENAI_MODEL` (default `gpt-4o-mini`), `GATEWAY_URL` (default `http://127.0.0.1:8001/mcp`; the lab's name), `PORT` (default `8080`);
  - tools-gateway: `DATA_DIR` (default `data/generated`), `HOST` (default `127.0.0.1`), `PORT` (default `8001`).
- **Clean Architecture rules (engineering spec §6):**
  - no `domain/` folder in a service unless it has rules;
  - every port has at least two implementations (fake + real; `LLM_PROVIDER` gives ollama + openai, with bedrock planned);
  - errors never echo PII.
- `mypy --strict` covers `services/*`. The import-linter gains a layers contract per service, an independence contract between services, and `datagen` must not import services.
- **Docker Compose is deferred to M2,** when Keycloak arrives. M1 runs as two local processes (`make run-tools`, `make run-orchestrator`).
- Work only on `develop`; no AI attribution; each task ends with `make check` green; the last task adds journal entries.

## Review Focus
1. **Unknown ids reach the tools** (`SKU-9999`, `O9999`, `S999`). The tool must return a clear "not found" result, not crash the MCP session. *Test:* Task 3 `test_unknown_ids_return_not_found_result`.
2. **Malformed tool input** (`sku="'; DROP"`, empty strings, `limit=-5`, `limit=10_000`). It must be rejected or clamped with a clear message. *Test:* Task 2 `test_input_validation`.
3. **Tool output leaks PII.** No tool result may contain a CPF, CNH, plate, email, phone or person name from the data. *Test:* Task 3 `test_no_tool_output_contains_personal_data` (scans every tool's output against the values in `customers`/`drivers`/`suppliers` contacts).
4. **OpenAI selected without a key, or the gateway down.** The orchestrator must fail at startup with a clear config error, or answer with a clear "tools unavailable" message, not a stack trace. *Tests:* Task 4 `test_openai_requires_key`; Task 5 `test_gateway_unreachable_returns_error_payload`.
5. **Empty or huge prompts at `/invocations`.** Expect 400-style payloads (`{"error": ...}`) for an empty prompt or one over 4000 characters. *Test:* Task 5 `test_invocation_validation`.

---

### Task 1: Domain entities

**Files:**
- Create: `packages/domain/src/supplychain/domain/{catalog.py,orders.py,quality.py}`
- Test: `packages/domain/tests/test_entities.py`

**Interfaces (produces), all `@dataclass(frozen=True, slots=True)`:**
- `catalog.py`:
  - `Sku` VO: pattern `SKU-[0-9]{4}`, with `parse`/`is_valid` like the identifiers, raising `InvalidIdentifierError("SKU")`;
  - `Supplier(id: str, name: str, cnpj: Cnpj, city: str, uf: str, rating: int)`, with rating in 1..5;
  - `InventoryItem(sku: Sku, name: str, category: str, supplier_id: str, stock: int, reorder_point: int, unit_cost: Decimal)`, with property `needs_reorder: bool` (`stock <= reorder_point`) and stock ≥ 0.
- `orders.py`:
  - `class OrderStatus(StrEnum)`: placed, picked, shipped, delivered, returned;
  - `OrderItem(sku: Sku, qty: int)` with qty ≥ 1;
  - `Order(id: str, customer_id: str, driver_id: str, items: tuple[OrderItem, ...], status: OrderStatus, created_at: date)`. Items must be non-empty, and it has property `total_units`.
- `quality.py`:
  - `class InspectionResult(StrEnum)`: pass_ = "pass", fail, conditional;
  - `Inspection(id: str, supplier_id: str, sku: Sku, result: InspectionResult, defect_rate: float, date: date)`, with defect_rate in [0, 1].
- Invalid invariants raise `DomainError` subclasses: `InvalidEntityError(entity: str, reason: str)`. The message is `f"invalid {entity}: {reason}"`, and reasons never include values.

- [ ] Write failing tests:
  - valid construction;
  - each invariant (rating 0, rating 6, negative stock, qty 0, empty items, defect_rate 1.5, bad SKU);
  - `needs_reorder`, `total_units`;
  - `OrderStatus("shipped")`.
- [ ] Run `uv run pytest packages/domain -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run again. Expected: PASS. Then `make check` green.
- [ ] Commit `feat(domain): catalog, order and quality entities`.

### Task 2: tools-gateway application layer (ports + use cases)

**Files:**
- Create: `services/tools-gateway/pyproject.toml` (`supplychain-tools-gateway`; deps: `supplychain-domain`, `mcp==2.3.*`, `pydantic-settings`, `uvicorn`)
- Create: `src/supplychain/tools_gateway/{__init__.py,application/__init__.py,application/ports.py,application/use_cases.py,application/dto.py,application/errors.py}`
- Test: `services/tools-gateway/tests/{fakes.py,test_use_cases.py}`

**Interfaces (produces):**
- `ports.py` defines `Protocol`s:
  - `InventoryRepository.get(sku: Sku) -> InventoryItem | None`, `.all() -> Sequence[InventoryItem]`;
  - `SupplierRepository.get(id) -> Supplier | None`, `.all()`;
  - `OrderRepository.get(id) -> Order | None`, `.all()`;
  - `InspectionRepository.all() -> Sequence[Inspection]`.
- `dto.py`: frozen dataclasses holding **only** the fields allowed by the data-minimisation constraint:
  - `ItemView(sku, name, category, supplier_id, stock, reorder_point, needs_reorder)`;
  - `SupplierView(id, name, city, uf, rating)`;
  - `OrderView(id, status, created_at, customer_id, driver_id, items: tuple[tuple[str, int], ...], total_units)`;
  - `InspectionView(id, supplier_id, sku, result, defect_rate, date)`;
  - `QualitySummary(supplier_id, inspections, pass_rate, avg_defect_rate, failed_skus: tuple[str, ...])`.

  Each has `to_dict() -> dict[str, object]` (JSON-safe: dates as ISO, Decimal not exposed).
- `errors.py`: `ToolError(Exception)`, `NotFoundError(ToolError)` (message `f"{kind} not found"`), `InvalidInputError(ToolError)`.
- `use_cases.py`: one class per tool, each taking its repositories in `__init__` and exposing `__call__`:
  - `GetItem(sku: str) -> ItemView`;
  - `ListLowStock(limit: int = 10) -> list[ItemView]` (sorted by `stock - reorder_point` ascending);
  - `GetSupplier(supplier_id: str) -> SupplierView`;
  - `ListSuppliers(min_rating: int = 1) -> list[SupplierView]`;
  - `GetOrderStatus(order_id: str) -> OrderView`;
  - `ListOrdersByStatus(status: str, limit: int = 20) -> list[OrderView]`;
  - `GetInspections(supplier_id: str | None = None, sku: str | None = None, limit: int = 20) -> list[InspectionView]`;
  - `SupplierQualitySummary(supplier_id: str) -> QualitySummary`.
- **Input rules:**
  - `limit` is clamped to 1..50;
  - ids are validated by pattern (`S\d{3}`, `O\d{4}`; SKU via `Sku.parse`) and raise `InvalidInputError("invalid <kind> id")`;
  - an unknown status raises `InvalidInputError`.

- [ ] Write failing tests with in-memory fakes (`fakes.py`: `InMemoryInventoryRepository(items)` etc.):
  - one test per use case;
  - `test_input_validation` (bad SKU, `limit` −5 → 1, `limit` 10_000 → 50, unknown status, SQL-ish string);
  - `test_not_found` per kind;
  - `test_views_have_no_personal_fields`: asserts the `dataclasses.fields` names of every view ∩ {cpf, cnh, plate, email, phone, name_of_person, contact_name, address, notes} is empty.
- [ ] Run `uv run pytest services/tools-gateway -q`. Expected: FAIL.
- [ ] Implement.
- [ ] Run again. Expected: PASS.
- [ ] Add a layers contract to the import-linter: `supplychain.tools_gateway.main` > `adapters` > `application`. Then `make check` green.
- [ ] Commit `feat(tools-gateway): use cases and repository ports`.

### Task 3: tools-gateway adapters (JSONL repositories, MCP server) + composition root

**Files:**
- Create: `src/supplychain/tools_gateway/adapters/{__init__.py,jsonl.py,mcp_server.py}`, `main.py`, `__main__.py`
- Test: `tests/test_jsonl_contract.py`, `tests/test_mcp_server.py`

**Interfaces:**
- `jsonl.load_repositories(data_dir: Path) -> Repositories` (a dataclass holding the 4 repos). It parses rows into domain entities via the domain constructors (e.g. `Cnpj.parse`, `Sku.parse`).
- `mcp_server.build_server(uc: UseCases) -> MCPServer`, where `UseCases` is a dataclass of the 8 use-case instances, defined in `application/use_cases.py`.
  - Tools are registered with the names below, and the descriptions written **for an LLM**: what the tool returns, when to use it, an example id.

  | Tool | Use case |
  |---|---|
  | `inventory___get_item` | GetItem |
  | `inventory___list_low_stock` | ListLowStock |
  | `suppliers___get_supplier` | GetSupplier |
  | `suppliers___list_suppliers` | ListSuppliers |
  | `orders___get_order_status` | GetOrderStatus |
  | `orders___list_orders_by_status` | ListOrdersByStatus |
  | `quality___get_inspections` | GetInspections |
  | `quality___supplier_quality_summary` | SupplierQualitySummary |

  - A `ToolError` becomes the result `{"error": str(e)}`, never an exception that breaks the session.
- `main.py`:
  - `Settings(BaseSettings)` with `DATA_DIR`, `HOST`, `PORT`;
  - `create_app(settings: Settings | None = None) -> Starlette` loads the repos, builds the use cases and the server, and returns `server.streamable_http_app()`;
  - `__main__` runs uvicorn.

- [ ] Write failing tests:
  - **Contract:** a parametrized fixture over `[in-memory fakes built from the same rows, JSONL repos from data/generated]` runs the same assertions (get existing, get missing → None, `all()` count = the `COUNTS` from datagen).
  - **MCP:** `server = build_server(...)` with the JSONL repos.
    - `await server.list_tools()` gives exactly the 8 names above.
    - `await server.call_tool("inventory___get_item", {"sku": "SKU-0001"})` contains `"stock"`.
    - `test_unknown_ids_return_not_found_result`.
    - `test_no_tool_output_contains_personal_data`: call every tool with valid args, then scan each result's text against all CPFs, CNHs, plates, emails, phones and person names (customers, drivers, supplier `contact_name`, inspection `inspector`) loaded from the JSONL.
- [ ] Run, see FAIL; implement; run, see PASS.
- [ ] Smoke: run `uv run python -m supplychain.tools_gateway`, then call `inventory___get_item` with an MCP client (`mcp.client.streamable_http.streamable_http_client`). Expected: stock returned. Stop the server.
- [ ] Makefile: `run-tools: uv run python -m supplychain.tools_gateway`. Then `make check` green.
- [ ] Commit `feat(tools-gateway): JSONL repositories and MCP server`.

### Task 4: orchestrator application + model factory

**Files:**
- Create: `services/orchestrator/pyproject.toml` (`supplychain-orchestrator`; deps: `strands-agents[ollama,openai]==1.68.*`, `bedrock-agentcore==1.28.*`, `pydantic-settings`). It does **not** depend on `supplychain-domain` until it needs it.
- Create: `src/supplychain/orchestrator/{__init__.py,application/{__init__.py,ports.py,use_cases.py,errors.py},adapters/{__init__.py,models.py}}`
- Test: `tests/test_answer_question.py`, `tests/test_models.py`

**Interfaces:**
- `ports.ChatAgent(Protocol).answer(prompt: str) -> str`.
- `errors.InvalidPromptError`, `errors.AgentUnavailableError`.
- `use_cases.AnswerQuestion(agent: ChatAgent, max_chars: int = 4000).__call__(prompt: str) -> str`:
  - strips the prompt;
  - empty → `InvalidPromptError("empty prompt")`;
  - longer than `max_chars` → `InvalidPromptError("prompt too long")`;
  - otherwise delegates; any exception from the agent becomes `AgentUnavailableError("agent unavailable")`, and the cause is kept via `raise … from`.
- `models.ModelSettings` (dataclass: provider, ollama_base_url, ollama_model, openai_api_key, openai_model).
- `models.make_model(s: ModelSettings) -> strands.models.Model`:
  - `ollama` → `OllamaModel(s.ollama_base_url, model_id=s.ollama_model)`;
  - `openai` → `OpenAIModel(client_args={"api_key": key}, model_id=s.openai_model)`, raising `ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")` if the key is empty;
  - `bedrock` → `NotImplementedError("bedrock provider arrives with the AWS phase")`;
  - anything else → `ValueError`.

- [ ] Write failing tests:
  - the use case with a `FakeChatAgent` (records prompts, returns canned text, or raises);
  - factory: ollama → `OllamaModel` instance; `test_openai_requires_key`; openai with key → `OpenAIModel`; bedrock → NotImplementedError; unknown → ValueError.
- [ ] Run, see FAIL; implement; run, see PASS.
- [ ] Add import-linter contracts:
  - layers for the orchestrator;
  - **independence** between `supplychain.tools_gateway` and `supplychain.orchestrator`;
  - `supplychain.datagen` must not import services.

  Then `make check` green.
- [ ] Commit `feat(orchestrator): AnswerQuestion use case and switchable model factory`.

### Task 5: orchestrator adapters (Strands agent, AgentCore app) + composition root

**Files:**
- Create: `adapters/strands_agent.py`, `adapters/agentcore_app.py`, `main.py`, `__main__.py`
- Test: `tests/test_agentcore_app.py`, `tests/test_strands_agent.py`, `tests/integration/test_end_to_end.py`

**Interfaces:**
- `strands_agent.StrandsChatAgent(model: Model, gateway_url: str, system_prompt: str = SYSTEM_PROMPT)` implements `ChatAgent`.
  - For each `answer`, it opens `MCPClient(url=gateway_url)`, lists the tools, runs `Agent(model=..., tools=..., system_prompt=..., callback_handler=None)` and returns `str(result).strip()`.
  - A fresh agent per call keeps answers stateless until M4 (memory).
  - `SYSTEM_PROMPT` is a constant: the role (supply-chain assistant for Rota Sul Logística), "use the tools for any data; never invent ids or numbers", and which tool prefix covers which domain.
- `agentcore_app.build_app(answer: AnswerQuestion) -> BedrockAgentCoreApp`. Its `@app.entrypoint` handler takes a payload `dict` and reads `payload.get("prompt", "")`:
  - success → `{"result": text}`;
  - `InvalidPromptError` → `{"error": str(e)}`;
  - `AgentUnavailableError` → `{"error": "tools or model unavailable"}`.
- `main.py`: `Settings(BaseSettings)` for the env vars in Global Constraints. `create_app(settings=None) -> BedrockAgentCoreApp` wires `make_model` → `StrandsChatAgent` → `AnswerQuestion` → `build_app`. `__main__` runs `app.run(port=settings.port)`.

- [ ] Write failing tests:
  - `test_agentcore_app.py` uses a starlette `TestClient(build_app(AnswerQuestion(FakeChatAgent(...))))`:
    - `GET /ping` → 200;
    - `POST /invocations {"prompt": "hi"}` → `{"result": ...}`;
    - `test_invocation_validation` (empty, and 4001 characters → `{"error": ...}`);
    - `test_gateway_unreachable_returns_error_payload` (the fake raises).
  - `test_strands_agent.py`: `StrandsChatAgent(model, "http://127.0.0.1:1/mcp").answer("x")` raises, and wrapped by `AnswerQuestion` it becomes `AgentUnavailableError`. This proves an unreachable gateway is handled.
  - `tests/integration/test_end_to_end.py` (marker `integration`, skipped unless `RUN_INTEGRATION=1`): start the tools gateway on a free port in a thread (uvicorn `Server`), ask the real Ollama "How many units of SKU-0001 are in stock?", and assert the answer contains SKU-0001's `stock` value from the JSONL.
- [ ] Run, see FAIL; implement; run, see PASS.
- [ ] Run `RUN_INTEGRATION=1 uv run pytest -m integration -q` locally with Ollama running. Expected: PASS. Record in the ledger how the 3B model behaved.
- [ ] Register the `integration` marker in pytest config, with `addopts` `-m "not integration"`. Makefile:
  - `run-orchestrator: uv run python -m supplychain.orchestrator`;
  - `ask: curl -s localhost:8080/invocations -d '{"prompt": "$(Q)"}'`.

  Then `make check` green.
- [ ] Commit `feat(orchestrator): Strands agent over MCP tools behind a BedrockAgentCoreApp`.

### Task 6: Docs and journal
- [ ] README:
  - Roadmap M1 → "done", M2 → "next";
  - status badge "M1 done · M2 next";
  - "Getting started" gains a "Run M1 locally" section (`make run-tools`, `make run-orchestrator`, `make ask Q="..."`, `LLM_PROVIDER=openai` with `OPENAI_API_KEY`).
- [ ] ADR 0004: MCP tool naming (`target___tool`) and data minimisation before M3.
- [ ] Journal `docs/journal/m1/01-tools-gateway.md` and `02-orchestrator.md`, plus index rows. Include the MCP 2.x rename, the spike, the 3B model's tool-calling behaviour, and the data-minimisation decision.
- [ ] Run `make check`, commit `docs: M1 README, ADR 0004 and journal`, push, and watch CI until green.
