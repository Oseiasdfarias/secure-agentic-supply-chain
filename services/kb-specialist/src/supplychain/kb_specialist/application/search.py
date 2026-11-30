"""SearchKnowledgeBase: retrieval with the documents treated as untrusted input (indirect prompt injection).

Every retrieved chunk passes the output guardrail before any model sees it:
- blocked (credentials, denied words) → withheld;
- flagged as a prompt attack → quarantined (the poisoned documents of the lab extension);
- otherwise masked as needed and wrapped in a ``<document>`` element that the prompt calls data.
"""

from __future__ import annotations

from dataclasses import dataclass

from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder, VectorStore
from supplychain.security.guardrails.delimit import neutralize_tag
from supplychain.security.guardrails.model import TraceEvent
from supplychain.security.guardrails.pipeline import GuardrailPipeline

TOP_K = 4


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
    def __init__(
        self, embedder: Embedder, store: VectorStore, guardrail: GuardrailPipeline, k: int = TOP_K
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._guardrail = guardrail
        self._k = k

    def __call__(self, query: str) -> SearchResult:
        if not query.strip():
            return SearchResult(())
        [vector] = self._embedder.embed([query.strip()])
        documents: list[str] = []
        trace: list[TraceEvent] = []
        for chunk in self._store.search(vector, self._k):
            # title and heading reach the model too (as attributes): they are checked with the text
            checked = self._guardrail.run(f"{chunk.title}\n{chunk.heading}\n{chunk.text}")
            if chunk.flagged:
                trace.append(TraceEvent("kb", "quarantined", chunk.source))
            elif checked.blocked:
                layer = next((e.layer for e in checked.trace if e.action == "blocked"), "guardrail")
                trace.append(TraceEvent("kb", "withheld", layer))
            elif any(e.action == "flagged" for e in checked.trace):
                trace.append(TraceEvent("kb", "quarantined", chunk.source))
            else:
                text = self._guardrail.run(chunk.text).text  # masked text (e.g. discount codes) of the body
                documents.append(delimit(chunk, text))
        trace.append(TraceEvent("kb", "retrieved", f"{len(documents)} documents"))
        return SearchResult(tuple(documents), tuple(trace))
