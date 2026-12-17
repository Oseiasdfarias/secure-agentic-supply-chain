"""SearchKnowledgeBase: retrieval with the documents treated as untrusted input (indirect prompt injection).

Every retrieved chunk passes the output guardrail before any model sees it:
- blocked (credentials, denied words) → withheld;
- flagged as a prompt attack → quarantined (the poisoned documents of the lab extension);
- otherwise masked as needed and wrapped in a ``<document>`` element that the prompt calls data.

Hybrid retrieval (P09, ADR 0023): with a keyword index, the vector and BM25 rankings of the first
``CANDIDATES`` chunks are fused by RRF. With a reranker, every candidate is screened first and only the clean,
masked text is reranked: a poisoned chunk never reaches the reranker's prompt either.
"""

from __future__ import annotations

from dataclasses import dataclass

from supplychain.kb_specialist.application.errors import KeywordIndexMissingError
from supplychain.kb_specialist.application.fusion import reciprocal_rank_fusion
from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder, KeywordSearch, Reranker, VectorStore
from supplychain.security.guardrails.delimit import neutralize_tag
from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.guardrails.pipeline import GuardrailPipeline

TOP_K = 4
CANDIDATES = 20  # how deep each retriever looks before fusion and reranking


@dataclass(frozen=True, slots=True)
class SearchResult:
    documents: tuple[str, ...]
    trace: tuple[TraceEvent, ...] = ()


def _attr(value: str) -> str:
    return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def delimit(chunk: Chunk, text: str) -> str:
    body = neutralize_tag(text, "document")  # a chunk can neither close its element nor open a fake one
    attrs = f'source="{_attr(chunk.source)}" title="{_attr(chunk.title)}" section="{_attr(chunk.heading)}"'
    return f"<document {attrs}>\n{body}\n</document>"


class SearchKnowledgeBase:
    def __init__(  # noqa: PLR0913 - three ports, the guardrail and the two optional stages
        self,
        embedder: Embedder,
        store: VectorStore,
        guardrail: GuardrailPipeline,
        k: int = TOP_K,
        *,
        keywords: KeywordSearch | None = None,
        reranker: Reranker | None = None,
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._guardrail = guardrail
        self._k = k
        self._keywords = keywords
        self._reranker = reranker

    def __call__(self, query: str) -> SearchResult:
        text = query.strip()
        if not text:
            return SearchResult(())
        [vector] = self._embedder.embed([text])
        widen = self._keywords is not None or self._reranker is not None
        depth = max(CANDIDATES, self._k) if widen else self._k
        ranked = self._store.search(vector, depth)
        trace: list[TraceEvent] = []
        if self._keywords is not None:
            try:
                ranked = reciprocal_rank_fusion([ranked, self._keywords.keyword_search(text, depth)])
            except KeywordIndexMissingError:  # an index from before P09: vectors only, and said so
                trace.append(TraceEvent("kb", "degraded", "keyword index missing: run make ingest"))
        if self._reranker is None:
            ranked = ranked[: self._k]  # screen only what will be delivered
        clean = [(chunk, body) for chunk in ranked if (body := self._screen(chunk, trace)) is not None]
        if self._reranker is not None and clean:
            clean = self._rerank(self._reranker, text, clean, trace)
        documents = tuple(delimit(chunk, body) for chunk, body in clean[: self._k])
        trace.append(TraceEvent("kb", "retrieved", f"{len(documents)} documents"))
        return SearchResult(documents, tuple(trace))

    def _screen(self, chunk: Chunk, trace: list[TraceEvent]) -> str | None:
        """The masked body of a clean chunk; None (and a trace event) for a quarantined or withheld one."""
        # title and heading reach the model too (as attributes): they are checked with the text
        checked = self._guardrail.run(f"{chunk.title}\n{chunk.heading}\n{chunk.text}")
        if chunk.flagged:
            trace.append(TraceEvent("kb", "quarantined", chunk.source))
            return None
        if checked.blocked:
            layer = next((e.layer for e in checked.trace if e.action == "blocked"), "guardrail")
            trace.append(TraceEvent("kb", "withheld", layer))
            return None
        if any(e.action == "flagged" for e in checked.trace):
            trace.append(TraceEvent("kb", "quarantined", chunk.source))
            return None
        return self._guardrail.run(chunk.text).text  # masked text (e.g. discount codes) of the body

    @staticmethod
    def _rerank(
        reranker: Reranker, query: str, clean: list[tuple[Chunk, str]], trace: list[TraceEvent]
    ) -> list[tuple[Chunk, str]]:
        try:
            order = reranker.rerank(query, [f"{c.title} — {c.heading}\n{body}" for c, body in clean])
        except Exception:  # a slow or broken reranker costs ranking quality, never the answer
            trace.append(TraceEvent("kb", "degraded", "reranker unavailable"))
            return clean
        picked = list(dict.fromkeys(i for i in order if isinstance(i, int) and 0 <= i < len(clean)))
        picked += [i for i in range(len(clean)) if i not in picked]  # what it left out keeps fused order
        trace.append(TraceEvent("kb", "reranked", f"{len(clean)} candidates"))
        return [clean[i] for i in picked]
