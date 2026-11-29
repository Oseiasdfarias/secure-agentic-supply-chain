"""Ports of the kb-specialist: the embedding model and the vector store (OpenSearch here, AOSS on AWS)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from supplychain.kb_specialist.application.model import Chunk


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One unit-length vector per text."""
        ...


class VectorStore(Protocol):
    def ensure_index(self) -> None: ...

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[list[float]]) -> None: ...

    def search(self, vector: list[float], k: int) -> list[Chunk]:
        """The ``k`` chunks nearest to ``vector``, nearest first."""
        ...
