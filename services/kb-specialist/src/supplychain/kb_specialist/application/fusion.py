"""Reciprocal Rank Fusion (Cormack et al., 2009): merge rankings by rank, not by score.

BM25 scores and cosine similarities live on different scales; RRF ignores the scores and adds
``1 / (k + rank)`` per list, so a chunk ranked well by both retrievers rises. k=60 is the paper's value and
OpenSearch's default for its RRF processor.
"""

from __future__ import annotations

from collections.abc import Sequence

from supplychain.kb_specialist.application.model import Chunk

RRF_K = 60


def reciprocal_rank_fusion(rankings: Sequence[Sequence[Chunk]], k: int = RRF_K) -> list[Chunk]:
    scores: dict[str, float] = {}
    chunks: dict[str, Chunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            chunks.setdefault(chunk.id, chunk)
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (k + rank)
    order = list(chunks)  # first seen wins a tie (sorted is stable)
    return [chunks[i] for i in sorted(order, key=lambda i: -scores[i])]
