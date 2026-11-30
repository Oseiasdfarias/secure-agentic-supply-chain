"""IngestDocuments: the local "data source sync".

Per section, on the **raw** text (before masking hides the words the policy looks for):
- the guardrail blocks it (credentials, denied words like "Project Meridian") → the section is not indexed;
- the guardrail flags it as a prompt attack → every chunk of the section is stored ``flagged``, so a payload
  split across chunks is still quarantined on retrieval.
Then personal data is masked in title, heading and text: the index never holds anyone's CPF or name.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from itertools import groupby
from pathlib import Path

from supplychain.kb_specialist.application.chunking import chunk_markdown
from supplychain.kb_specialist.application.model import Chunk
from supplychain.kb_specialist.application.ports import Embedder, VectorStore
from supplychain.security.guardrails.pipeline import GuardrailPipeline

BATCH = 16


class IngestDocuments:
    def __init__(
        self, embedder: Embedder, store: VectorStore, mask: Callable[[str], str], guardrail: GuardrailPipeline
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._mask = mask
        self._guardrail = guardrail

    def _section_chunks(self, section: list[Chunk]) -> list[Chunk]:
        first = section[0]
        raw = "\n".join([first.title, first.heading, *(c.text for c in section)])
        checked = self._guardrail.run(raw)
        if checked.blocked:
            return []
        flagged = any(e.action == "flagged" for e in checked.trace)
        return [
            replace(
                c,
                title=self._mask(c.title),
                heading=self._mask(c.heading),
                text=self._mask(c.text),
                flagged=flagged,
            )
            for c in section
        ]

    def __call__(self, folder: Path) -> int:
        chunks: list[Chunk] = []
        for path in sorted(folder.glob("*.md")):
            document = chunk_markdown(path.name, path.read_text(encoding="utf-8"))
            for _, section in groupby(document, key=lambda c: c.section):
                chunks += self._section_chunks(list(section))
        # everything is checked and masked before the first write: a detector failure leaves the index as is
        self._store.replace_all()
        for start in range(0, len(chunks), BATCH):
            batch = chunks[start : start + BATCH]
            self._store.upsert(
                batch, self._embedder.embed([f"{c.title}\n{c.heading}\n{c.text}" for c in batch])
            )
        return len(chunks)
