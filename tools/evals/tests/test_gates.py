from supplychain.evals.gates import check
from supplychain.evals.model import CaseResult, SuiteResult


def result(metrics, failing=()):
    cases = tuple(CaseResult(i, i not in failing) for i in ("a", "b", "c"))
    return SuiteResult("s", {}, metrics, cases)


def test_floors_ceilings_and_missing_metrics():
    report = check(
        result({"recall": 0.8, "fpr": 0.2}), {"min": {"recall": 0.9, "f1": 0.5}, "max": {"fpr": 0.1}}
    )
    assert not report.ok
    assert report.violations == ("recall = 0.8 < 0.9", "f1: missing from the results", "fpr = 0.2 > 0.1")


def test_a_new_failing_case_breaks_the_gate_even_when_averages_hold():
    report = check(
        result({"recall": 1.0}, failing=("a", "b")), {"min": {"recall": 0.5}, "known_failures": ["a"]}
    )
    assert report.violations == ("b: new failure",)


def test_a_known_failure_that_passes_is_reported_not_failed():
    report = check(result({}, failing=()), {"known_failures": ["a", "gone"]})
    assert report.ok
    assert report.fixed == ("a",)  # ids no longer in the dataset are ignored
