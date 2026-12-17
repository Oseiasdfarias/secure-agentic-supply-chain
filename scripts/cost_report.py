"""usage: python scripts/cost_report.py USAGE_JSONL REPORT_MD  (make cost-report)

Cost and tokens per persona, from the LiteLLM proxy's usage log (config/litellm/callbacks.py writes one JSON
line per model call). Local models carry an amortized cost per token (config.yaml), so local and external
calls show on one scale."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def report(lines: list[dict]) -> str:
    by_user: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_model: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for line in lines:
        for key, table in ((line.get("user") or "(unknown)", by_user), (_model(line), by_model)):
            t = table[key]
            t["calls"] += 1
            t["prompt"] += line.get("prompt_tokens") or 0
            t["completion"] += line.get("completion_tokens") or 0
            t["cost"] += line.get("cost") or 0.0
            t["seconds"] += line.get("seconds") or 0.0
    out = ["# Cost and tokens per persona", "", f"{len(lines)} model calls through the LiteLLM proxy.", ""]
    for title, table in (("Per persona", by_user), ("Per model alias (provider model)", by_model)):
        out += [
            f"## {title}",
            "",
            "| | Calls | Prompt tokens | Completion tokens | Cost (USD) | Avg s/call |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for key, t in sorted(table.items()):
            out.append(
                f"| {key} | {t['calls']:.0f} | {t['prompt']:.0f} | {t['completion']:.0f} | "
                f"{t['cost']:.6f} | {t['seconds'] / t['calls']:.1f} |"
            )
        out.append("")
    return "\n".join(out)


def _model(line: dict) -> str:
    return f"{line.get('alias') or '?'} ({line.get('provider_model') or '?'})"


def main() -> None:
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    target.write_text(report(rows(source)).rstrip("\n") + "\n", encoding="utf-8")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
