# M1 · 02 — Orchestrator: an AgentCore-compatible agent with a switchable LLM

- **Date:** 2026-11-29
- **Commits:** `9f32c8f..5792759`
- **Lab challenge:** C (the orchestrator calling gateway tools)

## Context
In the lab, the orchestrator ran on AgentCore Runtime. It read `GATEWAY_URL` from its environment and called the gateway's MCP tools. Here, the same contract runs locally, with the model chosen by configuration.

## What was built
- `services/orchestrator`, in Clean Architecture layers:
  - `application/`:
    - the `ChatAgent` port;
    - the `AnswerQuestion` use case: it strips the prompt, rejects empty prompts or prompts over 4000 characters, and turns any agent failure into `AgentUnavailableError` while keeping the cause;
    - errors that never echo the prompt.
  - `adapters/models.py`: `make_model()`, a Strategy/Factory that gives `ollama` (default, `qwen2.5:3b`) or `openai` (needs `OPENAI_API_KEY`). `bedrock` is reserved for the AWS phase.
  - `adapters/strands_agent.py`: `StrandsChatAgent`. For each question, it opens an `MCPClient(url=GATEWAY_URL)`, lists the tools and runs a Strands `Agent` with a system prompt that routes by tool prefix and says "never invent ids or numbers".
  - `adapters/agentcore_app.py`: a `BedrockAgentCoreApp` with `POST /invocations` (`{"prompt"}` → `{"result"}` or `{"error"}`) and `GET /ping`, on port 8080. This is the same HTTP contract as AgentCore Runtime.
  - `main.py`: the composition root, using the lab's env var names (`GATEWAY_URL`, `LLM_PROVIDER`, `OLLAMA_*`, `OPENAI_*`, `PORT`).
- `make run-tools`, `make run-orchestrator`, `make ask Q="..."` and `make integration`.

## How it works
1. The request arrives at `/invocations`.
2. `AnswerQuestion` validates it.
3. `StrandsChatAgent` connects to the gateway, gets the 8 tools and lets the model decide which to call.
4. The answer returns as `{"result": ...}`.

Failures (gateway down, model down) come back as `{"error": "tools or model unavailable"}`, with no host names or stack traces.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| A fresh Strands agent per question | One long-lived agent | Stateless until memory (M4), and no cross-user state leaks. |
| The model picked by `LLM_PROVIDER` | Hard-coded model | The same code runs locally (Ollama), in demos (OpenAI) and on AWS (Bedrock). |
| `AnswerQuestion` catches every exception from the agent | Let errors bubble | The caller gets one safe message; logs and tests keep the cause. |
| The e2e test in root `tests/integration` | Inside a service's tests | It wires both services. Each service's tests stay independent. |
| A layers contract per service, plus **independence** between services | Convention only | Breaking a boundary fails CI. 8 contracts are kept. |

## Problems and fixes
- **`bedrock-agentcore` emits deprecation warnings from its own code** (pydantic class config, `utcnow`). They are filtered by module in the pytest config, so our own warnings still show.
- **The unreachable-gateway test** needed `startup_timeout` to be injectable, so it runs in 2 seconds instead of 30.

## Verification
- Unit tests:
  - `AnswerQuestion`: delegation, empty prompt, too long, failure wrapped with its cause;
  - the model factory: Ollama, OpenAI with and without a key, bedrock planned, unknown provider;
  - the AgentCore app: `/ping`, result, validation errors, and the gateway-down payload not echoing the host;
  - an unreachable gateway becomes `AgentUnavailableError`.
- **End to end with a real model** (`make integration`, about 2 minutes on CPU). The gateway runs in a thread and the orchestrator asks `qwen2.5:3b` for SKU-0001's stock. **Passed.**
- **Live run:** three questions, all answered correctly and checked against the data:
  - the top 3 SKUs to reorder (SKU-0013, SKU-0019, SKU-0038);
  - S014's quality (4 inspections, 100% pass, 1.02% defects);
  - O0042's status (shipped, 32 units).

  Even a 3B model on CPU routed to the right tools, helped by the prefix routing and the tool descriptions.

## For the docs site
- A sequence diagram: user → `/invocations` → AnswerQuestion → Strands → MCP → use case → view.
- Show the same request working with `LLM_PROVIDER=ollama` and `openai`.

## Next
M2: Keycloak (OAuth2 client credentials), JWT verification in the orchestrator, and **scopes checked per tool** in the gateway. Docker Compose arrives with it.
