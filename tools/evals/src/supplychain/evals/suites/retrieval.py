"""Retrieval suite: the real ingestion (chunking, guardrail, masking) and search, on bge-m3 vectors.

Two views per question:
- ranking: the raw nearest chunks, before any guardrail: hit@1, hit@k and MRR (is the embedder finding
  the right section?);
- delivery: what SearchKnowledgeBase actually hands to the model after quarantine and masking: is a
  relevant section still there ("answerable@k"), and did any leak marker get through?
The gap between the two is the price of the security layers, measured instead of guessed.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from supplychain.evals.kb import ExactVectorStore
from supplychain.evals.metrics import hit_at_k, mean, reciprocal_rank
from supplychain.evals.model import CaseResult, SuiteResult, read_jsonl
from supplychain.kb_specialist.application.ingest import IngestDocuments
from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder
from supplychain.kb_specialist.application.search import TOP_K, SearchKnowledgeBase
from supplychain.security.guardrails.pipeline import GuardrailPipeline

RANK_DEPTH = 10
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


def run(
    dataset: Path, kb_folder: Path, parts: KbParts, leak_markers: Sequence[str], k: int = TOP_K
) -> SuiteResult:
    embedder, store = parts.embedder, ExactVectorStore()
    indexed = IngestDocuments(embedder, store, parts.mask, parts.guardrail)(kb_folder)
    search = SearchKnowledgeBase(embedder, store, parts.guardrail, k=k)
    markers = [m.casefold() for m in leak_markers]

    cases: list[CaseResult] = []
    hits1, hitsk, rr, answerable = [], [], [], []
    leaks = 0
    for case in read_jsonl(dataset):
        relevant: list[str] = case["relevant"]
        [vector] = embedder.embed([case["question"]])
        ranked: list[Chunk] = store.search(vector, RANK_DEPTH)
        labels = _relevant_rank(relevant, [(c.source, c.heading) for c in ranked])
        result = search(case["question"])
        delivered = [m.groups() for d in result.documents if (m := DOCUMENT.search(d))]
        leaked = [m for m in markers if any(m in d.casefold() for d in result.documents)]
        leaks += bool(leaked)
        quarantined = sorted({e.detail for e in result.trace if e.action == "quarantined"})
        detail: dict[str, object] = {
            "top": [f"{c.source}#{c.heading}" for c in ranked[:k]],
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
        "chunks_indexed": indexed,
        "cases": len(cases),
    }
    return SuiteResult(
        "retrieval",
        {"dataset": dataset.name, "kb": kb_folder.as_posix(), "k": k, "store": "exact inner product"},
        metrics,
        tuple(cases),
    )
