"""What a suite produces: aggregate metrics plus one line per case (the evidence behind each number)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class CaseResult:
    id: str
    passed: bool
    category: str = ""
    detail: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SuiteResult:
    suite: str
    config: Mapping[str, Any]
    metrics: Mapping[str, float]
    cases: tuple[CaseResult, ...]

    @property
    def failures(self) -> tuple[CaseResult, ...]:
        return tuple(c for c in self.cases if not c.passed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "config": dict(self.config),
            "metrics": dict(self.metrics),
            "cases": [
                {"id": c.id, "passed": c.passed, "category": c.category, "detail": dict(c.detail)}
                for c in self.cases
            ],
        }


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """The cases of a dataset: one JSON object per line; blank lines and // comments are skipped."""
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        try:
            case = json.loads(stripped)
        except json.JSONDecodeError as e:
            raise ValueError(f"{path.name}:{number}: invalid JSON") from e
        if not isinstance(case, dict) or "id" not in case:
            raise ValueError(f"{path.name}:{number}: a case is an object with an id")
        yield case
