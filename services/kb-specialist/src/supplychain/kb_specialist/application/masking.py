"""Masking for the knowledge base: every type of personal data is masked before indexing, but a PERSON
found by the statistical NER must at least look like a name. spaCy tags many capitalised Portuguese words
("Doze meses", "Sim", "Boas práticas"); masking those erased facts people ask about (M5 review)."""

from __future__ import annotations

import re

from supplychain.security.pii.model import Finding, PiiType
from supplychain.security.pii.ports import PiiDetector

# Two or more capitalised words, optionally joined by Portuguese particles: "Júlia Vieira", "Ana da Silva"
NAME = re.compile(r"[A-ZÀ-Ý][a-zà-ÿ]+(?:\s+(?:(?:da|de|do|das|dos|e)\s+)?[A-ZÀ-Ý][a-zà-ÿ]+)+")


class PlausibleNames:
    """A PiiDetector decorator that keeps PERSON findings only when the span is name-shaped."""

    def __init__(self, detector: PiiDetector) -> None:
        self._detector = detector

    def detect(self, text: str) -> list[Finding]:
        return [
            f
            for f in self._detector.detect(text)
            if f.kind is not PiiType.PERSON or NAME.fullmatch(text[f.start : f.end].strip())
        ]
