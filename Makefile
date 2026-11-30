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

# compact light and dark PNGs of site/diagrams/ for the README (needs Chrome)
diagrams:
	uv run --group docs python scripts/render_diagrams.py docs/img

data:
	uv run python -m supplychain.datagen data/generated

run-tools:
	uv run python -m supplychain.tools_gateway

run-kb:
	uv run python -m supplychain.kb_specialist

# chunk, mask and index data/kb into OpenSearch (needs make up and: ollama pull bge-m3)
ingest:
	docker compose run --rm kb-specialist /app/.venv/bin/python -m supplychain.kb_specialist ingest

run-orchestrator:
	uv run python -m supplychain.orchestrator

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

logs:
	docker compose logs -f --tail=50

# usage: make token PERSONA=analyst
token:
	@scripts/token.sh $(PERSONA)

.PHONY: check lint fmt typecheck test diagrams data run-tools run-kb ingest run-orchestrator ask integration up host-firewall down logs token
