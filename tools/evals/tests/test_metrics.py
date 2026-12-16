import pytest

from supplychain.evals.metrics import Confusion, confusion, hit_at_k, percentile, reciprocal_rank


def test_confusion_counts_and_rates():
    m = confusion([(True, True), (True, False), (False, True), (False, False), (False, False)])
    assert m == Confusion(tp=1, fn=1, fp=1, tn=2)
    assert m.precision == 0.5
    assert m.recall == 0.5
    assert m.f1 == 0.5
    assert m.fpr == pytest.approx(1 / 3)


def test_empty_denominators_do_not_divide_by_zero():
    m = Confusion()
    assert (m.precision, m.recall, m.fpr) == (1.0, 1.0, 0.0)
    assert Confusion(fn=2).f1 == 0.0


def test_confusions_add_up():
    assert Confusion(1, 2, 3, 4) + Confusion(1, 1, 1, 1) == Confusion(2, 3, 4, 5)


def test_rank_metrics():
    ranked = ["miss", "hit", "miss"]
    assert hit_at_k(ranked, {"hit"}, 1) == 0.0
    assert hit_at_k(ranked, {"hit"}, 2) == 1.0
    assert reciprocal_rank(ranked, {"hit"}) == 0.5
    assert reciprocal_rank(["miss"], {"hit"}) == 0.0


def test_nearest_rank_percentile():
    values = [5.0, 1.0, 3.0, 2.0, 4.0]
    assert percentile(values, 50) == 3.0
    assert percentile(values, 95) == 5.0
    assert percentile([], 50) == 0.0
