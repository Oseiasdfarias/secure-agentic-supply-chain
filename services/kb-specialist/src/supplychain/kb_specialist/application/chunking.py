"""Markdown → chunks: one per section, long sections split by paragraph under a size cap.

Bedrock's default chunking is ~300 tokens; sections are the natural unit of these short policy documents.
"""

from __future__ import annotations

import re

from supplychain.kb_specialist.application.model import Chunk

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
MAX_CHARS = 1200


def _split(text: str, max_chars: int) -> list[str]:
    parts: list[str] = []
    current = ""
    for raw in (p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()):
        paragraph = raw
        while len(paragraph) > max_chars:  # a single huge paragraph is cut hard
            parts.append(paragraph[:max_chars])
            paragraph = paragraph[max_chars:]
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) > max_chars:
            parts.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def chunk_markdown(source: str, text: str, max_chars: int = MAX_CHARS) -> list[Chunk]:
    sections: list[tuple[str, list[str]]] = []
    title = ""
    for line in text.splitlines():
        match = HEADING.match(line)
        if match:
            heading = match.group(2)
            title = title or heading
            sections.append((heading, []))
        elif sections:
            sections[-1][1].append(line)
        elif line.strip():
            sections.append(("", [line]))
    chunks: list[Chunk] = []
    for number, (heading, lines) in enumerate(sections):
        body = "\n".join(lines).strip()
        if not body:  # a heading with nothing under it (a title right before a subsection)
            continue
        for part in _split(body, max_chars):
            chunks.append(Chunk(source, title or source, heading, part, len(chunks), section=number))
    return chunks
