# P02: observabilidade com OpenTelemetry e Langfuse local — plano da fase

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Fase 2 do plano mestre
> [2026-12-16-backlog-local-e-site-de-estudo.md](2026-12-16-backlog-local-e-site-de-estudo.md).

**Goal:** Uma pergunta gera um único trace (orquestrador → gateway MCP → especialista A2A) com os spans do agente,
de cada chamada ao modelo e de cada ferramenta, com tokens e latência, visível no Langfuse local, sem PII.

**Architecture:** O código fala só OpenTelemetry. O Strands já emite os spans GenAI (`invoke_agent`, `chat`,
`execute_tool`). O MCP 2.3 propaga o contexto e cria spans no servidor sozinho. O que falta é:
- uma configuração comum dos três serviços (`security.telemetry`);
- um exportador que limpa PII antes de enviar;
- o span da requisição, com os eventos do security trace;
- a propagação no A2A, que é feita à mão (o cliente injeta o cabeçalho e o servidor o extrai);
- o Langfuse como destino opcional.

**Spec:** [docs/backlog.md § P02](../../backlog.md); o plano mestre, Fase 2.

## Global Constraints
- Valem as do plano mestre. A camada `application` não importa `opentelemetry`; os spans nascem nos
  adaptadores e na raiz de composição.
- Sem endpoint configurado não há exportação nem custo. Com ele, tudo o que sai passa pelo
  `ScrubbingSpanExporter`.
- O conteúdo das mensagens fica fora dos spans por padrão: `TRACE_CONTENT=off` liga a redação do próprio
  Strands (`OTEL_SEMCONV_STABILITY_OPT_IN=gen_ai_unredacted_attributes=`). Com `pseudonymized`, o texto
  (que já é pseudonimizado antes do modelo) vai para o span, mas continua passando pelo limpador.
- O Langfuse sobe num compose separado (`deploy/observability.compose.yaml`, projeto `sc-observability`),
  na porta 3100. Usa as imagens já locais e volumes `sc-observability_*`, e suas chaves vêm do `.env`,
  geradas pelo `scripts/init-env.sh`.
- Os serviços dentro do compose principal não exportam, porque a rede isolada (ADR 0010) não chega ao
  host. Os traces vêm dos serviços rodando no host (`make run-*`) e do harness de evals.

## Tasks

### Task 2.1: `security.telemetry`
**Files:** Create `packages/security/src/supplychain/security/telemetry.py` and
`packages/security/tests/unit/test_telemetry.py`. Modify `packages/security/pyproject.toml` (extra `telemetry`:
`opentelemetry-sdk>=1.30`, `opentelemetry-exporter-otlp-proto-http>=1.30`) and `pyproject.toml`
(import-linter: `supplychain.security.telemetry` cannot import services).

**Produces:**
- `scrub(value: str) -> str` = `logging_filter.anonymize`.
- `ScrubbingSpanExporter(inner: SpanExporter)`, which exports copies of the spans with every string attribute,
  string event attribute and status description passed through `scrub`.
- `TelemetrySettings(endpoint: str = "", headers: str = "", langfuse_public_key: str = "",
  langfuse_secret_key: str = "", content: str = "off")`.
- `basic_auth_header(public: str, secret: str) -> str`.
- `setup_tracing(service: str, s: TelemetrySettings, exporter: SpanExporter | None = None) -> TracerProvider | None`.
  It returns `None` when there is no endpoint and no exporter. Otherwise it sets the global provider,
  with resource `service.name` and `deployment.environment=local` and a `BatchSpanProcessor`
  (`SimpleSpanProcessor` when an exporter is injected), and the W3C propagators. It applies `content` to
  `OTEL_SEMCONV_STABILITY_OPT_IN` with `setdefault`.

**Tests:**
- `test_scrubbing_exporter_masks_cpf_in_attributes_events_and_status`
- `test_scrubbing_exporter_keeps_numbers_and_non_pii_text`
- `test_setup_without_endpoint_exports_nothing`
- `test_langfuse_keys_become_a_basic_auth_header`
- `test_content_off_turns_on_strands_redaction`

### Task 2.2: spans in the orchestrator, end to end with fakes
**Files:** Modify `services/orchestrator/.../main.py` (Settings `otel_exporter_otlp_endpoint`,
`otel_exporter_otlp_headers`, `langfuse_public_key`, `langfuse_secret_key`, `trace_content`, plus
`setup_tracing` in `create_app`), `adapters/agentcore_app.py` (request span), `adapters/kb_client.py`
(inject `traceparent`). Create `services/orchestrator/tests/adapters/test_tracing.py`.

**Produces:**
- The span `answer_question` (SERVER), with attributes `session.id`, `user.id` (= `client_id`),
  `langfuse.trace.name`, `security.blocked` and `security.events`. Each `TraceEvent` becomes a span event
  `security.<layer>` with `action` and `detail`.
- The span ends with an error status on `AgentUnavailableError` or a security-layer failure.

**Tests:**
- `test_a_question_produces_one_trace_with_agent_model_and_tool_spans`: fake model plus the real MCP gateway
  over HTTP, as in the agent suite. Asserts the same `trace_id` in `answer_question`, `invoke_agent`, `chat`
  and `execute_tool`, and in the gateway's server span; `gen_ai.usage.input_tokens` is present.
- `test_blocked_input_is_a_span_event_and_never_reaches_the_model`.
- `test_no_span_attribute_or_event_contains_a_cpf`: a question with a real CPF, and a tool called with a
  CPF (Review Focus 3). The CPF is not in any attribute or event of the exported spans.
- `test_kb_client_sends_traceparent`.

### Task 2.3: A2A and gateway on the server side
**Files:** Modify `services/kb-specialist/.../main.py` (`setup_tracing` plus ASGI middleware that extracts
`traceparent` and opens the `a2a.ask` span) and `services/tools-gateway/.../main.py` (`setup_tracing`).

**Tests:**
- `test_kb_specialist_continues_the_callers_trace`: an HTTP request with `traceparent` produces a span with
  the same `trace_id`.

### Task 2.4: Langfuse local, scores from the evals, demonstration
**Files:** Create `deploy/observability.compose.yaml`. Modify `scripts/init-env.sh` (`LANGFUSE_*` keys,
`LANGFUSE_NEXTAUTH_SECRET`, `LANGFUSE_SALT`, `LANGFUSE_ENCRYPTION_KEY`), `Makefile` (`traces-up`,
`traces-down`), `.env.example`, and `tools/evals` (option `--trace`: sets up tracing for the agent suite
and sends each case's result as a Langfuse score through the public API `POST /api/public/scores`, with
`traceId` taken from the case's span).

**Tests:**
- `test_eval_scores_are_posted_with_the_case_trace_id` (httpx MockTransport).
- `test_observability_compose_uses_only_local_images_and_own_volumes`: parses the YAML and checks the
  allowed image list and that no volume starts with `rastro_`.

**Demonstration (manual, recorded in the journal):**
1. `df -h` and `free -h`.
2. `make traces-up`.
3. `make eval SUITE=agent TRACE=1`.
4. Screenshots of the trace tree, the session and the scores, saved in `docs/assets/observability/`.
5. `make traces-down`.

### Task 2.5: ADR 0016, diário, backlog, portão, commit e push
- ADR 0016: OpenTelemetry for collection and Langfuse as the local destination. Covers the alternatives
  (Jaeger, Phoenix, Langfuse Cloud, AgentCore Observability), the content policy, and the measured cost of
  having tracing on.
- Journal M10 · 04, backlog P02 marked done, README (Observability section).

## Review Focus
1. An OTLP exporter that cannot reach the endpoint must not slow down or break the answer: the
   `BatchSpanProcessor` is asynchronous, and a test with an unreachable endpoint measures that.
2. A CPF inside a tool argument or a tool result (covered in 2.2).
3. A `traceparent` header that is malformed or forged: it is ignored and starts a new trace, and never
   breaks the A2A call.
