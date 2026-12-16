"""Reports: the full result as JSON (for diffs and tooling) and a short Markdown page (for people)."""

from __future__ import annotations

import json
from pathlib import Path

from supplychain.evals.gates import GateReport
from supplychain.evals.model import SuiteResult


def _fmt(value: object) -> str:
    if isinstance(value, float) and not value.is_integer():
        return f"{value:.3f}"
    if isinstance(value, float):
        return str(int(value))
    return str(value)


def markdown(result: SuiteResult, gate: GateReport | None = None) -> str:
    lines = [f"# Eval: {result.suite}", ""]
    lines += [f"- **{k}:** `{v}`" for k, v in result.config.items()]
    headline = {k: v for k, v in result.metrics.items() if ":" not in k}
    breakdown = {k: v for k, v in result.metrics.items() if ":" in k}
    lines += ["", "| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {_fmt(v)} |" for k, v in headline.items()]
    if breakdown:
        lines += ["", "<details><summary>Breakdown</summary>", "", "| Metric | Value |", "|---|---|"]
        lines += [f"| {k} | {_fmt(v)} |" for k, v in breakdown.items()]
        lines += ["", "</details>"]
    if gate is not None:
        lines += ["", f"**Gate:** {'passed' if gate.ok else 'FAILED'}"]
        lines += [f"- {v}" for v in gate.violations]
        if gate.fixed:
            lines += [
                f"- known failure now passing: `{c}` (remove it from thresholds.yaml)" for c in gate.fixed
            ]
    failures = result.failures
    lines += ["", f"## Failing cases ({len(failures)} of {len(result.cases)})", ""]
    if failures:
        lines += ["| Case | Category | Detail |", "|---|---|---|"]
        for c in failures:
            detail = json.dumps(dict(c.detail), ensure_ascii=False).replace("|", "\\|")
            lines.append(f"| `{c.id}` | {c.category} | `{detail}` |")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def write(result: SuiteResult, out_dir: Path, name: str, gate: GateReport | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    as_json, as_md = out_dir / f"{name}.json", out_dir / f"{name}.md"
    payload = result.to_dict() | (
        {"gate": {"ok": gate.ok, "violations": list(gate.violations)}} if gate else {}
    )
    as_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    as_md.write_text(markdown(result, gate), encoding="utf-8")
    return [as_json, as_md]
