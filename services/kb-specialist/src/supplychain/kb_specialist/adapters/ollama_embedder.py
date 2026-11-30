"""Embedder on Ollama (/api/embed). bge-m3: multilingual (Portuguese documents) and 1024 dimensions,
the same size as the lab's Titan Text Embeddings V2. Vectors are normalised, so inner product = cosine."""

from __future__ import annotations

import math
from collections.abc import Sequence

import httpx

from supplychain.kb_specialist.application.errors import KnowledgeBaseUnavailableError


class OllamaEmbedder:
    def __init__(self, client: httpx.Client, model: str) -> None:
        self._client = client
        self._model = model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            response = self._client.post("/api/embed", json={"model": self._model, "input": list(texts)})
            response.raise_for_status()
            vectors = response.json()["embeddings"]
            return [_unit([float(x) for x in v]) for v in vectors]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:  # down, or an unexpected answer
            raise KnowledgeBaseUnavailableError from e


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]
