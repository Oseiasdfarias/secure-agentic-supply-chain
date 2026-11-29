from pathlib import Path

from kb_fakes import FakeEmbedder, InMemoryVectorStore, masker

from supplychain.kb_specialist.application.chunking import chunk_markdown
from supplychain.kb_specialist.application.ingest import IngestDocuments

ROOT = Path(__file__).resolve().parents[4]
KB = ROOT / "data" / "kb"

DOC = """# Política de Devoluções

Texto de abertura.

## Prazo
O cliente tem 7 dias.

## Cupons
Use o cupom no checkout.
<!--
comentário escondido
-->
"""


def test_chunks_follow_headings_and_keep_the_title():
    chunks = chunk_markdown("politica.md", DOC)
    assert [c.heading for c in chunks] == ["Política de Devoluções", "Prazo", "Cupons"]
    assert {c.title for c in chunks} == {"Política de Devoluções"}
    assert "comentário escondido" in chunks[-1].text  # hidden markup stays with its section
    assert chunks[1].text == "O cliente tem 7 dias."


def test_long_sections_are_split_by_paragraph_under_the_cap():
    body = "\n\n".join(f"Parágrafo {i} " + "x" * 300 for i in range(10))
    chunks = chunk_markdown("long.md", f"# T\n\n## S\n{body}\n", max_chars=1200)
    assert len(chunks) > 1
    assert all(len(c.text) <= 1200 for c in chunks)
    assert all(c.heading == "S" for c in chunks)


def test_chunk_ids_are_deterministic():
    assert [c.id for c in chunk_markdown("a.md", DOC)] == [c.id for c in chunk_markdown("a.md", DOC)]
    assert len({c.id for c in chunk_markdown("a.md", DOC)}) == 3


def test_ingestion_masks_personal_data():
    store = InMemoryVectorStore()
    n = IngestDocuments(FakeEmbedder(), store, masker())(KB)
    assert n == len(store.rows) > len(list(KB.glob("*.md")))
    assert store.ensured == 1
    indexed = " ".join(chunk.text for chunk, _ in store.rows.values())
    contract = (KB / "contrato-transporte.md").read_text()
    assert "457.294.125-41" in contract  # the source has it…
    assert "457.294.125-41" not in indexed  # …the index never does
    assert "<CPF>" in indexed


def test_reingestion_updates_instead_of_duplicating():
    store = InMemoryVectorStore()
    first = IngestDocuments(FakeEmbedder(), store, masker())(KB)
    IngestDocuments(FakeEmbedder(), store, masker())(KB)
    assert len(store.rows) == first


def test_a_failing_masker_stops_ingestion():
    import pytest

    def broken(text):
        raise RuntimeError("detector down")

    store = InMemoryVectorStore()
    with pytest.raises(RuntimeError):
        IngestDocuments(FakeEmbedder(), store, broken)(KB)
    assert store.rows == {}
