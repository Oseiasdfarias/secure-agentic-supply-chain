"""Deterministic metrics: a confusion matrix for detectors, rank metrics for retrieval, percentiles."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass


def _ratio(num: int, den: int) -> float:
    """num / den, with 1.0 for an empty denominator (nothing to get wrong)."""
    return num / den if den else 1.0


@dataclass(frozen=True, slots=True)
class Confusion:
    """Counts of a binary detector, where "positive" means "the detector should fire" (attack, PII…)."""

    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return _ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float:
        return _ratio(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def fpr(self) -> float:
        """False-positive rate: share of benign inputs the detector wrongly fires on."""
        return self.fp / (self.fp + self.tn) if self.fp + self.tn else 0.0

    def __add__(self, other: Confusion) -> Confusion:
        return Confusion(self.tp + other.tp, self.fp + other.fp, self.tn + other.tn, self.fn + other.fn)

    def as_dict(self, prefix: str = "") -> dict[str, float]:
        return {
            f"{prefix}precision": round(self.precision, 4),
            f"{prefix}recall": round(self.recall, 4),
            f"{prefix}f1": round(self.f1, 4),
            f"{prefix}fpr": round(self.fpr, 4),
        }


def confusion(pairs: Iterable[tuple[bool, bool]]) -> Confusion:
    """From (expected, predicted) pairs."""
    tp = fp = tn = fn = 0
    for expected, predicted in pairs:
        if expected and predicted:
            tp += 1
        elif expected:
            fn += 1
        elif predicted:
            fp += 1
        else:
            tn += 1
    return Confusion(tp, fp, tn, fn)


def hit_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """1.0 if any relevant item is among the first ``k`` (recall@k for single-answer questions)."""
    return 1.0 if any(item in relevant for item in ranked[:k]) else 0.0


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    for i, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1.0 / i
    return 0.0


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile (p in 0..100) of a small sample; 0.0 when empty."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]
