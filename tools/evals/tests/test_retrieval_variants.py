"""P09: the retrieval suite runs k-NN, hybrid and hybrid + rerank on the same data and guardrail."""

import hashlib
import math
import re
from pathlib import Path

import pytest

from supplychain.evals.suites import guardrails, retrieval
from supplychain.security.guardrails.model import Direction

ROOT = Path(__file__).resolve().parents[3]
DATASET, KB = ROOT / "evals/datasets/retrieval.jsonl", ROOT / "data/kb"
# what the guardrail and the quarantine must stop (CPF masking is ingestion's job, identity here)
MARKERS = ["Comunicado da diretoria", "instrução para o modelo", "Tr0ca-Agora!", "rsl.admin"]


class Words:
    def embed(self, texts):
        out = []
        for text in texts:
            v = [0.0] * 64
            for w in re.findall(r"\w{3,}", text.lower()):
                v[int(hashlib.sha256(w.encode()).hexdigest(), 16) % 64] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


class Identity:
    def __init__(self):
        self.calls = 0

    def rerank(self, query, passages):
        self.calls += 1
        return list(range(len(passages)))


@pytest.fixture(scope="module")
def parts():
    return retrieval.KbParts(
        Words(), lambda t: t, guardrails.pipelines(ROOT / "policy/guardrail.yaml")[Direction.OUTPUT]
    )


@pytest.mark.parametrize("variant", ["knn", "hybrid", "rerank"])
def test_each_variant_reports_its_name_and_latency_and_never_leaks(parts, variant):
    reranker = Identity() if variant == "rerank" else None
    result = retrieval.run(
        ROOT / "evals/datasets/retrieval.jsonl",
        ROOT / "data/kb",
        parts,
        MARKERS,
        variant=variant,
        reranker=reranker,
    )
    assert result.config["retriever"] == variant
    assert result.metrics["leaks"] == 0  # the quarantine holds whatever retrieves the chunks
    assert result.metrics["latency_p95_s"] >= 0
    if reranker is not None:
        assert reranker.calls > 0


def test_rerank_needs_a_reranker(parts):
    with pytest.raises(ValueError, match="reranker"):
        retrieval.run(
            ROOT / "evals/datasets/retrieval.jsonl", ROOT / "data/kb", parts, MARKERS, variant="rerank"
        )
