test:
	uv run --group dev --group data pytest -q

diagrams:
	scripts/render-diagrams.sh docs/img

data:
	PYTHONPATH=src uv run --group data python -m data.generate data/generated

.PHONY: test diagrams data
