check: lint typecheck test

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run lint-imports

fmt:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:
	uv run pytest -q

# copy the Mermaid diagrams of site/diagrams/ into the README
diagrams:
	uv run python scripts/sync_diagrams.py

# parse every Mermaid diagram with the Mermaid CLI (needs Node.js; CHROME=/path/to/chrome is optional)
diagrams-check:
	scripts/check_diagrams.sh

# export the AWS diagram (draw.io, page 1 English, page 2 Portuguese) to light and dark SVGs
# headless Linux: make diagrams-aws DRAWIO="xvfb-run -a drawio --no-sandbox"
DRAWIO ?= drawio
AWS_DRAWIO = docs/diagrams/aws-architecture.drawio
diagrams-aws:
	$(DRAWIO) -x -f svg --theme light --embed-svg-fonts false -b 10 -p 1 -o docs/img/aws-architecture.svg $(AWS_DRAWIO)
	$(DRAWIO) -x -f svg --theme dark --embed-svg-fonts false -b 10 -p 1 -o docs/img/aws-architecture-dark.svg $(AWS_DRAWIO)
	$(DRAWIO) -x -f svg --theme light --embed-svg-fonts false -b 10 -p 2 -o docs/img/aws-architecture-pt-BR.svg $(AWS_DRAWIO)
	$(DRAWIO) -x -f svg --theme dark --embed-svg-fonts false -b 10 -p 2 -o docs/img/aws-architecture-pt-BR-dark.svg $(AWS_DRAWIO)

data:
	uv run python -m supplychain.datagen data/generated

# evals (P01): make eval SUITE=offline|guardrails|pii|retrieval|memory|agent [MODEL=qwen2.5:3b] [REPEATS=1]
# offline needs nothing running; retrieval and memory need Ollama + bge-m3; agent needs Ollama + MODEL (or
# LLM_PROVIDER=openai). GUARDS=model|cascade|cascade-gray|all compares the model-based guardrails (P03,
# Ollama + GUARDRAIL_JUDGE_MODEL). Reports land in evals/reports/ (JSON + Markdown).
SUITE ?= offline
eval:
	uv run python -m supplychain.evals $(SUITE) $(if $(MODEL),--model $(MODEL)) $(if $(REPEATS),--repeats $(REPEATS)) $(if $(GUARDS),--guards $(GUARDS)) $(if $(TRACE),--trace)

# P10 (ADR 0025): the AWS IaC is validated, never applied from here. init downloads the AWS provider
# (~120 MB) unless TF_PLUGIN_DIR points to a local copy; the policy tests run in `make check` anyway.
iac-check:
	terraform -chdir=infra/terraform fmt -check
	terraform -chdir=infra/terraform init -backend=false -input=false $(if $(TF_PLUGIN_DIR),-plugin-dir=$(TF_PLUGIN_DIR))
	terraform -chdir=infra/terraform validate

# the regression gate (thresholds in evals/thresholds.yaml): deterministic suites, as in CI
eval-check:
	uv run python -m supplychain.evals offline --check

run-tools:
	uv run python -m supplychain.tools_gateway

run-kb:
	uv run python -m supplychain.kb_specialist

# chunk, mask and index data/kb into OpenSearch (needs make up and: ollama pull bge-m3)
ingest:
	docker compose run --rm kb-specialist /app/.venv/bin/python -m supplychain.kb_specialist ingest

run-orchestrator:
	uv run python -m supplychain.orchestrator

# the model gateway (P11): LiteLLM proxy on :4000, aliases in config/litellm/config.yaml; usage in .data/
# (needs: uv tool install 'litellm[proxy]==1.109.1'; then LLM_PROVIDER=litellm for the orchestrator)
run-litellm:
	cd config/litellm && export POLICY_PATH=../../policy/data-classification.yaml \
	  LITELLM_USAGE_LOG=../../.data/litellm-usage.jsonl \
	  OLLAMA_BASE_URL=$$(grep -m1 '^OLLAMA_BASE_URL=' ../../.env | cut -d= -f2-) \
	  LITELLM_MASTER_KEY=$$(grep -m1 '^LITELLM_MASTER_KEY=' ../../.env | cut -d= -f2-) \
	  OPENAI_API_KEY=$$(grep -m1 '^OPENAI_API_KEY=' ../../.env | cut -d= -f2-) && \
	litellm --config config.yaml --port 4000 --host 127.0.0.1

# cost and tokens per persona, from the proxy's usage log
cost-report:
	uv run python scripts/cost_report.py .data/litellm-usage.jsonl evals/reports/cost-by-persona.md

# async mode (P12): consumes queue:questions in Valkey, keeps each answer under result:<job id> for an hour
run-worker:
	uv run python -m supplychain.orchestrator.worker

# usage: make ask PERSONA=analyst Q="How many units of SKU-0013 are in stock?"
ask:
	@scripts/ask.sh $(or $(PERSONA),analyst) "$(Q)"

integration:
	RUN_INTEGRATION=1 uv run pytest -m integration

up:
	scripts/init-env.sh
	docker compose up -d --wait

# closes the private network's path to services listening on the host (needs root; see ADR 0010)
host-firewall:
	sudo scripts/host-firewall.sh

down:
	docker compose down

# re-record docs/img/panel-demo.gif: sign-in, a blocked injection, a CPF pseudonymized and revealed, a reorder
# awaiting approval. Needs the stack and the panel up (default: the local BFF on :8000; or URL=http://localhost:8088)
demo-gif:
	cd web && npm run build --silent
	uv run python scripts/record_demo_gif.py $(if $(URL),--url $(URL)) $(if $(THEME),--theme $(THEME))

# re-record docs/img/langfuse-demo.gif and the annotated langfuse-*.png the site's observability page
# describes. Needs make traces-up and traced runs of the last day (make eval SUITE=agent TRACE=1)
demo-gif-langfuse:
	uv run python scripts/record_langfuse_gif.py $(if $(URL),--url $(URL))

logs:
	docker compose logs -f --tail=50

# usage: make token PERSONA=analyst
token:
	@scripts/token.sh $(PERSONA)

# Langfuse, the local destination of the OpenTelemetry traces (P02). Only images already on this machine.
traces-up:
	scripts/init-env.sh
	docker compose --env-file .env -f deploy/observability.compose.yaml up -d --wait
	@echo "Langfuse: http://localhost:3100 (admin@supplychain.local, LANGFUSE_ADMIN_PASSWORD in .env)"
	@echo "Export: OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:3100/api/public/otel, or: make eval SUITE=agent TRACE=1"

traces-down:
	docker compose --env-file .env -f deploy/observability.compose.yaml down

.PHONY: traces-up traces-down check lint fmt typecheck test diagrams diagrams-check diagrams-aws data run-tools run-kb ingest run-orchestrator run-worker run-litellm cost-report demo-gif demo-gif-langfuse ask integration up host-firewall down logs token eval eval-check iac-check
