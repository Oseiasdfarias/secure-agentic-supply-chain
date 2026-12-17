"""Embedder for memory records on Ollama (/api/embed), P08. The same model as the knowledge base (bge-m3,
multilingual, 1024 dimensions); a copy of the kb-specialist adapter, because services never import each
other. Errors propagate: the memory store catches them and falls back to word overlap."""

from __future__ import annotations

import math
from collections.abc import Sequence

import httpx


class OllamaEmbedder:
    def __init__(self, client: httpx.Client, model: str) -> None:
        self._client = client
        self._model = model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        response = self._client.post("/api/embed", json={"model": self._model, "input": list(texts)})
        response.raise_for_status()
        return [_unit([float(x) for x in v]) for v in response.json()["embeddings"]]


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]
