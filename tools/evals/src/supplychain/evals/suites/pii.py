"""PII suite: the Presidio detector against labelled spans, scored per type and overall (micro average).

Detections are first resolved the way the Pseudonymizer resolves them (tokens skipped, the longest of
overlapping spans kept), so the suite scores what production acts on. A span is a true positive when it
overlaps an expected value of the same type; each expected value counts once. A span of the wrong type
is both a miss and a false alarm, as it would be in prod: the policy acts per type. Only types, ids and
offsets go into the report, never the values.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from supplychain.evals.metrics import Confusion
from supplychain.evals.model import CaseResult, SuiteResult, read_jsonl
from supplychain.security.pii.model import Finding, PiiType
from supplychain.security.pii.ports import PiiDetector
from supplychain.security.pii.service import _outside_tokens, _without_overlaps  # the prod resolution


def _spans(text: str, entities: list[list[str]], case_id: str) -> list[tuple[PiiType, int, int]]:
    spans = []
    for kind, value in entities:
        start = text.find(value)
        if start < 0:
            raise ValueError(f"{case_id}: {kind} value is not in the text")
        spans.append((PiiType(kind), start, start + len(value)))
    return spans


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def score_case(
    expected: list[tuple[PiiType, int, int]], found: list[Finding]
) -> tuple[Counter[str], list[str], list[str]]:
    """Per-type tp/fp/fn counts (keys like "CPF:tp"), plus the missed and spurious types."""
    counts: Counter[str] = Counter()
    matched: set[int] = set()
    spurious: list[str] = []
    for f in found:
        hit = next(
            (
                i
                for i, (kind, start, end) in enumerate(expected)
                if i not in matched and kind == f.kind and _overlaps((start, end), (f.start, f.end))
            ),
            None,
        )
        if hit is None:
            counts[f"{f.kind.value}:fp"] += 1
            spurious.append(f.kind.value)
        else:
            matched.add(hit)
            counts[f"{f.kind.value}:tp"] += 1
    missed = [kind.value for i, (kind, _, _) in enumerate(expected) if i not in matched]
    for kind in missed:
        counts[f"{kind}:fn"] += 1
    return counts, missed, spurious


def run(dataset: Path, detector: PiiDetector) -> SuiteResult:
    totals: Counter[str] = Counter()
    cases: list[CaseResult] = []
    for case in read_jsonl(dataset):
        expected = _spans(case["text"], case["entities"], case["id"])
        found = _without_overlaps(_outside_tokens(detector.detect(case["text"]), case["text"]))
        counts, missed, spurious = score_case(expected, found)
        totals.update(counts)
        cases.append(
            CaseResult(
                case["id"],
                not missed and not spurious,
                case["category"],
                {"expected": sorted(k.value for k, _, _ in expected), "missed": missed, "spurious": spurious},
            )
        )

    def matrix(kind: str | None) -> Confusion:
        keys = [t.value for t in PiiType] if kind is None else [kind]
        return Confusion(
            tp=sum(totals[f"{k}:tp"] for k in keys),
            fp=sum(totals[f"{k}:fp"] for k in keys),
            fn=sum(totals[f"{k}:fn"] for k in keys),
        )

    overall = matrix(None)
    metrics: dict[str, float] = {
        "precision": round(overall.precision, 4),
        "recall": round(overall.recall, 4),
        "f1": round(overall.f1, 4),
        "cases": len(cases),
        "negative_cases_clean": round(
            sum(c.passed for c in cases if c.category == "negative")
            / max(1, sum(c.category == "negative" for c in cases)),
            4,
        ),
    }
    for t in PiiType:
        m = matrix(t.value)
        if m.tp + m.fn + m.fp:
            metrics[f"type:{t.value}:recall"] = round(m.recall, 4)
            metrics[f"type:{t.value}:precision"] = round(m.precision, 4)
    return SuiteResult("pii", {"dataset": dataset.name, "detector": "presidio"}, metrics, tuple(cases))
