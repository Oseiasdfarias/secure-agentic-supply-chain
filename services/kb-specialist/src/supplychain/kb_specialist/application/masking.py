"""Masking for the knowledge base: every type of personal data is masked before indexing.

The statistical NER also tags capitalised Portuguese words as PERSON ("Doze meses", "Sim", "Boas práticas"),
and masking those erased facts people ask about. A PERSON finding is dropped only when **every** word in it
is a known common word; anything else stays masked (when in doubt, it is a name)."""

from __future__ import annotations

import re

from supplychain.security.pii.model import Finding, PiiType
from supplychain.security.pii.ports import PiiDetector

WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
# words that start sentences and headings in company documents; the composition root adds stop words
DOCUMENT_WORDS = frozenset(
    {
        "lotes", "lote", "boas", "práticas", "cronograma", "previsto", "glossário", "operação", "prazo",
        "partes", "objeto", "vigência", "fase", "período", "entrega", "categoria", "estoque", "fornecedor",
        "comunicado", "interno", "classificação", "confidencial", "obrigações", "contratante", "motorista",
    }
)  # fmt: skip


class PlausibleNames:
    """A PiiDetector decorator that drops PERSON findings made only of common words."""

    def __init__(self, detector: PiiDetector, common_words: frozenset[str] = frozenset()) -> None:
        self._detector = detector
        self._common = DOCUMENT_WORDS | {w.casefold() for w in common_words}

    def _common_only(self, span: str) -> bool:
        words = WORD.findall(span)
        return bool(words) and all(w.casefold() in self._common for w in words)

    def detect(self, text: str) -> list[Finding]:
        return [
            f
            for f in self._detector.detect(text)
            if f.kind is not PiiType.PERSON or not self._common_only(text[f.start : f.end])
        ]
