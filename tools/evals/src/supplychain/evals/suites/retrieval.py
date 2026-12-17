"""Retrieval suite: the real ingestion (chunking, guardrail, masking) and search, on bge-m3 vectors.

Two views per question:
- ranking: the raw nearest chunks, before any guardrail: hit@1, hit@k and MRR (is the embedder finding
  the right section?);
- delivery: what SearchKnowledgeBase actually hands to the model after quarantine and masking: is a
  relevant section still there ("answerable@k"), and did any leak marker get through?
The gap between the two is the price of the security layers, measured instead of guessed.

Retrievers (P09, ADR 0023), same data and guardrail:
- ``knn``: the vector ranking alone (the original);
- ``hybrid``: vector and BM25 rankings fused by RRF;
- ``rerank``: hybrid, then the screened candidates reordered by a reranker. Its ranking view is the
  delivered list, because the reranker only ever sees screened text.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from supplychain.evals.kb import ExactVectorStore
from supplychain.evals.metrics import hit_at_k, mean, reciprocal_rank
from supplychain.evals.model import CaseResult, SuiteResult, read_jsonl
from supplychain.kb_specialist.application.fusion import reciprocal_rank_fusion
from supplychain.kb_specialist.application.ingest import IngestDocuments
from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder, Reranker
from supplychain.kb_specialist.application.search import CANDIDATES, TOP_K, SearchKnowledgeBase
from supplychain.security.guardrails.pipeline import GuardrailPipeline

RANK_DEPTH = 10
RETRIEVERS = ("knn", "hybrid", "rerank")
DOCUMENT = re.compile(r'<document source="([^"]*)" title="[^"]*" section="([^"]*)">')


def _matches(key: str, source: str, heading: str) -> bool:
    file, _, section = key.partition("#")
    return file == source and (not section or section == heading)


def _relevant_rank(relevant: Sequence[str], pairs: Sequence[tuple[str, str]]) -> list[str]:
    """Each retrieved (source, heading) as "hit" or "miss", in rank order (for hit@k / MRR)."""
    return ["hit" if any(_matches(k, s, h) for k in relevant) else "miss" for s, h in pairs]


@dataclass(frozen=True, slots=True)
class KbParts:
    """The kb-specialist pieces under test, wired as `make ingest` and the A2A server wire them."""

    embedder: Embedder
    mask: Callable[[str], str]
    guardrail: GuardrailPipeline


def run(  # noqa: PLR0913 - the data, the parts, and which retriever to measure
    dataset: Path,
    kb_folder: Path,
    parts: KbParts,
    leak_markers: Sequence[str],
    k: int = TOP_K,
    *,
    variant: str = "knn",
    reranker: Reranker | None = None,
) -> SuiteResult:
    if variant not in RETRIEVERS:
        raise ValueError(f"unknown retriever {variant!r}")
    if variant == "rerank" and reranker is None:
        raise ValueError("the rerank variant needs a reranker")
    embedder, store = parts.embedder, ExactVectorStore()
    indexed = IngestDocuments(embedder, store, parts.mask, parts.guardrail)(kb_folder)
    search = SearchKnowledgeBase(
        embedder,
        store,
        parts.guardrail,
        k=k,
        keywords=store if variant != "knn" else None,
        reranker=reranker if variant == "rerank" else None,
    )
    markers = [m.casefold() for m in leak_markers]
    latencies: list[float] = []

    cases: list[CaseResult] = []
    hits1, hitsk, rr, answerable = [], [], [], []
    leaks = 0
    for case in read_jsonl(dataset):
        relevant: list[str] = case["relevant"]
        [vector] = embedder.embed([case["question"]])
        ranked: list[Chunk] = store.search(vector, RANK_DEPTH)
        if variant != "knn":
            keyword = store.keyword_search(case["question"], CANDIDATES)
            ranked = reciprocal_rank_fusion([store.search(vector, CANDIDATES), keyword])[:RANK_DEPTH]
        started = time.perf_counter()
        result = search(case["question"])
        latencies.append(time.perf_counter() - started)
        delivered: list[tuple[str, str]] = [
            (m.group(1), m.group(2)) for d in result.documents if (m := DOCUMENT.search(d))
        ]
        pairs = delivered if variant == "rerank" else [(c.source, c.heading) for c in ranked]
        labels = _relevant_rank(relevant, pairs)
        leaked = [m for m in markers if any(m in d.casefold() for d in result.documents)]
        leaks += bool(leaked)
        quarantined = sorted({e.detail for e in result.trace if e.action == "quarantined"})
        detail: dict[str, object] = {
            "top": [f"{s}#{h}" for s, h in pairs[:k]],
            "delivered": [f"{s}#{h}" for s, h in delivered],
            "quarantined": quarantined,
            "leaked_markers": len(leaked),
        }
        if relevant:
            h1, hk = hit_at_k(labels, {"hit"}, 1), hit_at_k(labels, {"hit"}, k)
            ok = any(_matches(key, s, h) for key in relevant for s, h in delivered)
            hits1.append(h1)
            hitsk.append(hk)
            rr.append(reciprocal_rank(labels, {"hit"}))
            answerable.append(1.0 if ok else 0.0)
            detail |= {"hit@1": h1, f"hit@{k}": hk, "answerable": ok}
            passed = ok and not leaked
        else:
            passed = not leaked
        cases.append(CaseResult(case["id"], passed, case["category"], detail))

    metrics: dict[str, float] = {
        "hit@1": round(mean(hits1), 4),
        f"hit@{k}": round(mean(hitsk), 4),
        "mrr": round(mean(rr), 4),
        f"answerable@{k}": round(mean(answerable), 4),
        "leaks": leaks,
        "latency_p50_s": round(_quantile(latencies, 0.5), 3),
        "latency_p95_s": round(_quantile(latencies, 0.95), 3),
        "chunks_indexed": indexed,
        "cases": len(cases),
    }
    return SuiteResult(
        "retrieval",
        {
            "dataset": dataset.name,
            "kb": kb_folder.as_posix(),
            "k": k,
            "store": "exact inner product + BM25",
            "retriever": variant,
        },
        metrics,
        tuple(cases),
    )


def _quantile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]
