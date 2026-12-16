from supplychain.evals.suites.pii import score_case
from supplychain.security.pii.model import Finding, PiiType


def test_overlap_of_the_same_type_is_a_hit_and_wrong_type_is_miss_plus_false_alarm():
    expected = [(PiiType.CPF, 10, 24), (PiiType.PERSON, 30, 40)]
    found = [Finding(PiiType.CPF, 12, 24, 0.9), Finding(PiiType.ADDRESS, 30, 40, 0.8)]
    counts, missed, spurious = score_case(expected, found)
    assert counts == {"CPF:tp": 1, "ADDRESS:fp": 1, "PERSON:fn": 1}
    assert missed == ["PERSON"]
    assert spurious == ["ADDRESS"]


def test_each_expected_value_counts_once():
    expected = [(PiiType.PHONE, 0, 12)]
    counts, _, spurious = score_case(
        expected, [Finding(PiiType.PHONE, 0, 6, 1), Finding(PiiType.PHONE, 6, 12, 1)]
    )
    assert counts == {"PHONE:tp": 1, "PHONE:fp": 1}
    assert spurious == ["PHONE"]
