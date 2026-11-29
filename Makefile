test:
	uv run --group dev pytest -q

diagrams:
	scripts/render-diagrams.sh docs/img

.PHONY: test diagrams
