test:
	uv run pytest -q

diagrams:
	scripts/render-diagrams.sh docs/img

data:
	uv run python -m supplychain.datagen data/generated

.PHONY: test diagrams data
