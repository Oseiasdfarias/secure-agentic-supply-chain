"""Content filters (HATE, INSULTS, MISCONDUCT, VIOLENCE) behind a port; a small PT/EN lexicon for now.

The lexicons are illustrative, not exhaustive: a moderation model can replace LexiconContentClassifier
behind the same ContentClassifier port (and Bedrock Guardrails does this in the AWS phase).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Protocol

from supplychain.security.guardrails.normalize import fold

LEXICON_DIR = Path(__file__).parent / "lexicons"
CATEGORIES = ("HATE", "INSULTS", "MISCONDUCT", "VIOLENCE")
SCORE_PER_HIT = 0.5


class ContentClassifier(Protocol):
    def classify(self, text: str) -> dict[str, float]:
        """Score per category, 0.0 … 1.0."""
        ...


def load_terms(name: str) -> tuple[str, ...]:
    path = LEXICON_DIR / f"{name}.txt"
    lines = path.read_text(encoding="utf-8").splitlines()
    return tuple(fold(line) for line in lines if line.strip() and not line.startswith("#"))


def phrase_pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    alternatives = "|".join(re.escape(t).replace(r"\ ", r"\s?") for t in sorted(terms, key=len, reverse=True))
    return re.compile(rf"\b(?:{alternatives})\b")


class LexiconContentClassifier:
    def __init__(self) -> None:
        self._patterns = {c: phrase_pattern(load_terms(c.lower())) for c in CATEGORIES}

    def classify(self, text: str) -> dict[str, float]:
        folded = fold(text)
        return {c: min(1.0, SCORE_PER_HIT * len(p.findall(folded))) for c, p in self._patterns.items()}
