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

diagrams:
	scripts/render-diagrams.sh docs/img

data:
	uv run python -m supplychain.datagen data/generated

run-tools:
	uv run python -m supplychain.tools_gateway

run-orchestrator:
	uv run python -m supplychain.orchestrator

# usage: make ask Q="How many units of SKU-0001 are in stock?"
ask:
	@curl -s localhost:8080/invocations -H 'Content-Type: application/json' -d '{"prompt": "$(Q)"}'; echo

integration:
	RUN_INTEGRATION=1 uv run pytest -m integration

up:
	scripts/init-env.sh
	docker compose up -d --wait

down:
	docker compose down

logs:
	docker compose logs -f --tail=50

# usage: make token PERSONA=analyst
token:
	@scripts/token.sh $(PERSONA)

.PHONY: check lint fmt typecheck test diagrams data run-tools run-orchestrator ask integration up down logs token
