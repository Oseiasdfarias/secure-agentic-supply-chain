"""Knowledge-base model: a chunk of a company document, the unit that is embedded and retrieved."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Chunk:
    source: str  # file name, e.g. "politica-devolucoes.md"
    title: str  # the document's first heading
    heading: str  # the section the text belongs to
    text: str
    position: int = 0  # order inside the document

    @property
    def id(self) -> str:
        """Deterministic: re-ingesting a document updates its chunks instead of duplicating them."""
        return hashlib.sha256(f"{self.source}|{self.position}".encode()).hexdigest()[:32]
