"""Read the diagram models (docs/diagrams/models/*.js) so tests can check what the diagrams say."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "docs" / "diagrams" / "models"
NAMES = sorted(p.stem for p in MODELS.glob("*.js"))


def load(name: str) -> dict:
    text = (MODELS / f"{name}.js").read_text().strip()
    prefix = "window.MODEL = "
    assert text.startswith(prefix), f"{name}.js must start with 'window.MODEL = '"
    assert text.endswith(";"), f"{name}.js must end with ';'"
    return json.loads(text[len(prefix) : -1])


def items(model: dict) -> list[dict]:
    out: list[dict] = []

    def walk(xs: list[dict]) -> None:
        for it in xs:
            out.append(it)
            if it["type"] == "zone":
                walk(it["children"])

    walk(model["children"])
    return out


def labelled_edges(model: dict) -> set[tuple[str, str, str]]:
    """(source title + sub, target title + sub, label): what a reader sees for each arrow."""
    nodes = {it["id"]: f"{it['title']} {it['sub']}".strip() for it in items(model) if it["type"] == "node"}
    return {(nodes[e["src"]], nodes[e["dst"]], e["label"]) for e in model["edges"]}
