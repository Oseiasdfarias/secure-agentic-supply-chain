test:
	uv run --group dev --group diagrams pytest -q

diagrams:
	uv run --group diagrams python -m diagrams_src.build docs/img

.PHONY: test diagrams
