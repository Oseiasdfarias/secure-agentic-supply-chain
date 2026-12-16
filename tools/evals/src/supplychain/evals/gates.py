"""Regression gates: metric floors and ceilings, plus the list of cases known to fail today.

A known failure is a measured gap (e.g. paraphrased attacks the heuristic misses), recorded so the gate
is strict about everything else: any *new* failing case breaks the build, even if the averages hold.
A known failure that starts passing is reported, so the list can be tightened.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from supplychain.evals.model import SuiteResult


@dataclass(frozen=True, slots=True)
class GateReport:
    violations: tuple[str, ...]
    fixed: tuple[str, ...]  # known failures that now pass

    @property
    def ok(self) -> bool:
        return not self.violations


def load_thresholds(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: expected a mapping of suites")
    return raw


def check(result: SuiteResult, spec: Mapping[str, Any]) -> GateReport:
    violations: list[str] = []
    for name, floor in (spec.get("min") or {}).items():
        value = result.metrics.get(name)
        if value is None:
            violations.append(f"{name}: missing from the results")
        elif value < floor:
            violations.append(f"{name} = {value} < {floor}")
    for name, ceiling in (spec.get("max") or {}).items():
        value = result.metrics.get(name)
        if value is None:
            violations.append(f"{name}: missing from the results")
        elif value > ceiling:
            violations.append(f"{name} = {value} > {ceiling}")
    known = set(spec.get("known_failures") or [])
    failing = {c.id for c in result.failures}
    violations += [f"{case}: new failure" for case in sorted(failing - known)]
    ids = {c.id for c in result.cases}
    fixed = tuple(sorted((known - failing) & ids))
    return GateReport(tuple(violations), fixed)
