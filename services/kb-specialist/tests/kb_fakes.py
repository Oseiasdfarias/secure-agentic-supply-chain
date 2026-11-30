"""Fakes for the kb-specialist ports: a deterministic bag-of-words embedder and an in-memory store."""

import hashlib
import math
import re


class FakeEmbedder:
    DIMS = 64

    def embed(self, texts):
        out = []
        for text in texts:
            v = [0.0] * self.DIMS
            for word in re.findall(r"\w{3,}", text.lower()):
                v[int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.DIMS] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


class InMemoryVectorStore:
    def __init__(self) -> None:
        self.rows: dict[str, tuple[object, list[float]]] = {}
        self.ensured = 0

    def ensure_index(self):
        self.ensured += 1

    def replace_all(self):
        self.ensured += 1
        self.rows.clear()

    def upsert(self, chunks, vectors):
        for chunk, vector in zip(chunks, vectors, strict=True):
            self.rows[chunk.id] = (chunk, vector)

    def search(self, vector, k):
        scored = sorted(
            self.rows.values(), key=lambda row: -sum(a * b for a, b in zip(vector, row[1], strict=True))
        )
        return [chunk for chunk, _ in scored[:k]]


def masker():
    """The ingestion masker: the real Presidio-free test detector, every type masked."""
    from orchestrator_fakes import SimpleDetector

    from supplychain.kb_specialist.application.masking import PlausibleNames
    from supplychain.security.pii.model import PiiType
    from supplychain.security.pii.policy import Action, DataPolicy
    from supplychain.security.pii.service import Pseudonymizer
    from supplychain.security.pii.vaults import InMemoryVault

    p = Pseudonymizer(
        PlausibleNames(SimpleDetector(), frozenset({"doze", "sim"})),
        InMemoryVault(),
        DataPolicy(dict.fromkeys(PiiType, Action.MASK)),
    )
    return lambda text: p.pseudonymize(text, "kb-ingest").text


def ingest(store, mask=None):
    from orchestrator_fakes import guardrails

    from supplychain.kb_specialist.application.ingest import IngestDocuments

    return IngestDocuments(FakeEmbedder(), store, mask or masker(), guardrails()[1])


def ingested_store():
    """The real KB documents, chunked and masked, in the in-memory store."""
    from pathlib import Path

    store = InMemoryVectorStore()
    ingest(store)(Path(__file__).resolve().parents[3] / "data" / "kb")
    return store
