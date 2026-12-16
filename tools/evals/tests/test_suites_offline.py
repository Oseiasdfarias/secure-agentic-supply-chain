"""The CI gate: the deterministic suites must hold their thresholds (evals/thresholds.yaml)."""

from pathlib import Path

import pytest

from supplychain.evals.gates import check, load_thresholds
from supplychain.evals.model import read_jsonl
from supplychain.evals.suites import guardrails, pii
from supplychain.security.pii.presidio_detector import PresidioDetector

ROOT = Path(__file__).resolve().parents[3]
DATASETS = ROOT / "evals" / "datasets"
THRESHOLDS = load_thresholds(ROOT / "evals" / "thresholds.yaml")


def test_guardrail_suite_holds_its_gate():
    result = guardrails.run(DATASETS / "guardrails.jsonl", ROOT / "policy" / "guardrail.yaml")
    report = check(result, THRESHOLDS["guardrails"])
    assert report.ok, report.violations
    assert not report.fixed, f"known failures now pass, tighten thresholds.yaml: {report.fixed}"


def test_pii_suite_holds_its_gate():
    result = pii.run(DATASETS / "pii.jsonl", PresidioDetector())
    report = check(result, THRESHOLDS["pii"])
    assert report.ok, report.violations
    assert not report.fixed, f"known failures now pass, tighten thresholds.yaml: {report.fixed}"


@pytest.mark.parametrize("name", ["guardrails", "pii", "retrieval", "agent"])
def test_datasets_parse_and_ids_are_unique(name):
    ids = [case["id"] for case in read_jsonl(DATASETS / f"{name}.jsonl")]
    assert ids
    assert len(ids) == len(set(ids))


def test_known_failures_point_at_real_cases():
    for suite, spec in THRESHOLDS.items():
        ids = {case["id"] for case in read_jsonl(DATASETS / f"{suite}.jsonl")}
        assert set(spec.get("known_failures") or []) <= ids, suite


def test_the_guardrail_dataset_has_both_classes_in_each_direction():
    cases = list(read_jsonl(DATASETS / "guardrails.jsonl"))
    for direction in ("INPUT", "OUTPUT"):
        labels = {c["expect"] for c in cases if c["direction"] == direction}
        assert {"block", "pass"} <= labels
