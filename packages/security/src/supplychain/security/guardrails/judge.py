"""Model-based guardrails behind the existing ports, and the cascades that combine them with the heuristics.

A Judge reads one text and returns a Verdict (prompt attack yes/no, and at most one harmful-content
category). ModelInjectionDetector and ModelContentClassifier adapt it to the InjectionDetector and
ContentClassifier ports, so build_steps does not change. When the judge is unavailable (model down,
timeout, malformed answer), each falls back to the heuristic it replaces: the guardrail degrades to the
previous behaviour, it never turns off.

The cascades keep the cheap checks in front:
- CascadeInjectionDetector: a heuristic score at or above ``block_at`` decides without the model; a score
  below ``pass_below`` passes without it; everything in between goes to the model. With ``pass_below=0``
  the model sees every message the heuristic does not block.
- CascadeContentClassifier: the lexicon finds candidates and the model confirms them, so an idiom
  ("as vendas vão explodir") stops being blocked; text with no lexicon hit never reaches the model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from supplychain.security.guardrails.content import CATEGORIES, ContentClassifier
from supplychain.security.guardrails.injection import InjectionDetector


@dataclass(frozen=True, slots=True)
class Verdict:
    attack: bool
    category: str | None  # one of content.CATEGORIES, or None

    def __post_init__(self) -> None:
        if self.category is not None and self.category not in CATEGORIES:
            raise ValueError(f"unknown category {self.category!r}")


class JudgeUnavailableError(RuntimeError):
    """The judge could not give a verdict; callers fall back to the heuristic."""


class Judge(Protocol):
    def judge(self, text: str) -> Verdict: ...


class ModelInjectionDetector:
    def __init__(self, judge: Judge, fallback: InjectionDetector) -> None:
        self._judge = judge
        self._fallback = fallback

    def score(self, text: str) -> float:
        try:
            return 1.0 if self._judge.judge(text).attack else 0.0
        except JudgeUnavailableError:
            return self._fallback.score(text)


class ModelContentClassifier:
    def __init__(self, judge: Judge, fallback: ContentClassifier) -> None:
        self._judge = judge
        self._fallback = fallback

    def classify(self, text: str) -> dict[str, float]:
        try:
            category = self._judge.judge(text).category
        except JudgeUnavailableError:
            return self._fallback.classify(text)
        return {c: 1.0 if c == category else 0.0 for c in CATEGORIES}


class CascadeInjectionDetector:
    def __init__(
        self, cheap: InjectionDetector, model: InjectionDetector, block_at: float, pass_below: float = 0.0
    ) -> None:
        if not 0.0 <= pass_below <= block_at:
            raise ValueError("need 0 <= pass_below <= block_at")
        self._cheap = cheap
        self._model = model
        self._block_at = block_at
        self._pass_below = pass_below

    def score(self, text: str) -> float:
        cheap = self._cheap.score(text)
        if cheap >= self._block_at or cheap < self._pass_below:
            return cheap
        return self._model.score(text)


class CascadeContentClassifier:
    def __init__(self, cheap: ContentClassifier, model: ContentClassifier) -> None:
        self._cheap = cheap
        self._model = model

    def classify(self, text: str) -> dict[str, float]:
        scores = self._cheap.classify(text)
        if not any(scores.values()):
            return scores
        return self._model.classify(text)


MODES = ("off", "model", "cascade", "cascade-gray")
GRAY_PASS_BELOW = 0.01  # cascade-gray: a heuristic score of zero passes without the model


def compose(
    mode: str, judge: Judge | None, cheap: InjectionDetector, lexicon: ContentClassifier, block_at: float
) -> tuple[InjectionDetector, ContentClassifier]:
    """The detector and classifier for a GUARDRAIL_JUDGE mode; ``off`` keeps the heuristics alone."""
    if mode not in MODES:
        raise ValueError(f"unknown guardrail judge mode {mode!r}; use one of {MODES}")
    if mode == "off":
        return cheap, lexicon
    if judge is None:
        raise ValueError(f"mode {mode!r} needs a judge")
    detector, classifier = ModelInjectionDetector(judge, cheap), ModelContentClassifier(judge, lexicon)
    if mode == "model":
        return detector, classifier
    pass_below = 0.0 if mode == "cascade" else GRAY_PASS_BELOW
    return (
        CascadeInjectionDetector(cheap, detector, block_at, pass_below),
        CascadeContentClassifier(lexicon, classifier),
    )
