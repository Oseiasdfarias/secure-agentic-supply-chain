"""Write tables as JSONL: one row per line, sorted by id, sorted keys, UTF-8."""

from __future__ import annotations

import json
from pathlib import Path

from supplychain.datagen.tables import Tables


def write(tables: Tables, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, rows in tables.items():
        path = out_dir / f"{name}.jsonl"
        ordered = sorted(rows, key=lambda r: str(r["id"]))
        lines = (json.dumps(r, ensure_ascii=False, sort_keys=True) for r in ordered)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths.append(path)
    return paths
