"""Eval-side adapters for the kb-specialist ports: an exact in-memory k-NN store and an embedding cache.

The store stands in for OpenSearch (exact inner product instead of HNSW, so retrieval quality is measured
without the index's approximation). The cache keeps bge-m3 vectors on disk, keyed by model and text hash,
so re-running the suite after a dataset change embeds only the new text.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder


class ExactVectorStore:
    def __init__(self) -> None:
        self._rows: dict[str, tuple[Chunk, list[float]]] = {}

    def ensure_index(self) -> None:
        return None

    def replace_all(self) -> None:
        self._rows.clear()

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[list[float]]) -> None:
        for chunk, vector in zip(chunks, vectors, strict=True):
            self._rows[chunk.id] = (chunk, vector)

    def search(self, vector: list[float], k: int) -> list[Chunk]:
        def score(row: tuple[Chunk, list[float]]) -> float:
            return sum(a * b for a, b in zip(vector, row[1], strict=True))

        return [chunk for chunk, _ in sorted(self._rows.values(), key=score, reverse=True)[:k]]

    def __len__(self) -> int:
        return len(self._rows)


class CachedEmbedder:
    def __init__(self, inner: Embedder, cache_file: Path, model: str) -> None:
        self._inner = inner
        self._file = cache_file
        self._model = model
        self._cache: dict[str, list[float]] = (
            json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
        )

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{self._model}\n{text}".encode()).hexdigest()

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if self._key(t) not in self._cache]
        if missing:
            for text, vector in zip(missing, self._inner.embed(missing), strict=True):
                self._cache[self._key(text)] = vector
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(json.dumps(self._cache), encoding="utf-8")
        return [self._cache[self._key(t)] for t in texts]
