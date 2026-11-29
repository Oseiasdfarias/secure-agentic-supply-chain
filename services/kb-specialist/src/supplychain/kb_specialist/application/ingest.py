"""IngestDocuments: the local "data source sync". Personal data is masked **before** anything is indexed:
the knowledge base answers questions about procedures, it has no reason to hold anyone's CPF."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from supplychain.kb_specialist.application.chunking import chunk_markdown
from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder, VectorStore

BATCH = 16


class IngestDocuments:
    def __init__(self, embedder: Embedder, store: VectorStore, mask: Callable[[str], str]) -> None:
        self._embedder = embedder
        self._store = store
        self._mask = mask

    def __call__(self, folder: Path) -> int:
        chunks: list[Chunk] = []
        for path in sorted(folder.glob("*.md")):
            for chunk in chunk_markdown(path.name, path.read_text(encoding="utf-8")):
                chunks.append(replace(chunk, text=self._mask(chunk.text), heading=self._mask(chunk.heading)))
        # everything is masked before the first write: a detector failure leaves the index untouched
        self._store.ensure_index()
        for start in range(0, len(chunks), BATCH):
            batch = chunks[start : start + BATCH]
            self._store.upsert(
                batch, self._embedder.embed([f"{c.title}\n{c.heading}\n{c.text}" for c in batch])
            )
        return len(chunks)
