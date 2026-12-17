"""Eval-side adapters for the kb-specialist ports: an exact in-memory k-NN store and an embedding cache.

The store stands in for OpenSearch (exact inner product instead of HNSW, so retrieval quality is measured
without the index's approximation). Its keyword search is Okapi BM25 (k1=1.2, b=0.75, OpenSearch's
defaults) over the title, heading and body (what the embedding saw), lowercase, without stopwords.
The cache keeps bge-m3 vectors on disk, keyed by model and text hash, so re-running the suite after a
dataset change embeds only the new text.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from pathlib import Path

from spacy.lang.pt.stop_words import STOP_WORDS as PT_STOP_WORDS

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

    def keyword_search(self, query: str, k: int) -> list[Chunk]:
        # the same text the embedding saw, like the index's searchable field
        docs = [
            (chunk, _tokens(f"{chunk.title}\n{chunk.heading}\n{chunk.text}"))
            for chunk, _ in self._rows.values()
        ]
        if not docs:
            return []
        average = sum(len(t) for _, t in docs) / len(docs)
        terms = set(_tokens(query))
        df = {t: sum(1 for _, toks in docs if t in toks) for t in terms}
        scored: list[tuple[float, Chunk]] = []
        for chunk, toks in docs:
            score = 0.0
            for t in terms:
                tf = toks.count(t)
                if tf:
                    idf = math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
                    score += (
                        idf
                        * tf
                        * (BM25_K1 + 1)
                        / (tf + BM25_K1 * (1 - BM25_B + BM25_B * len(toks) / average))
                    )
            if score > 0:
                scored.append((score, chunk))
        return [chunk for _, chunk in sorted(scored, key=lambda row: -row[0])[:k]]

    def __len__(self) -> int:
        return len(self._rows)


BM25_K1, BM25_B = 1.2, 0.75


def _tokens(text: str) -> list[str]:
    """Lowercase words without Portuguese stopwords (the index's ``brazilian`` analyzer also stems)."""
    return [w for w in re.findall(r"\w+", text.casefold()) if w not in STOPWORDS]


STOPWORDS = frozenset(w.casefold() for w in PT_STOP_WORDS)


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
