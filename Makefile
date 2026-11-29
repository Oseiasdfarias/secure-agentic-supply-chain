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

.PHONY: check lint fmt typecheck test diagrams data
