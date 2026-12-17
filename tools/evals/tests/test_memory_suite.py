"""P08: the memory suite scores recall and consolidation for any store built by a factory."""

import hashlib
import math
import re
from datetime import timedelta
from pathlib import Path

from supplychain.evals.suites import memory
from supplychain.orchestrator.adapters.sqlite_memory import SqliteMemoryStore

ROOT = Path(__file__).resolve().parents[3]
DATASET = ROOT / "evals/datasets/memory.jsonl"


class Words:
    """A bag-of-words embedder: enough to exercise the suite without Ollama."""

    def embed(self, texts):
        out = []
        for text in texts:
            v = [0.0] * 64
            for w in re.findall(r"\w{3,}", text.lower()):
                v[int(hashlib.sha256(w.encode()).hexdigest(), 16) % 64] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


def lexical(path):
    return SqliteMemoryStore(path, "evals", timedelta(days=30))


def semantic(path):
    return SqliteMemoryStore(path, "evals", timedelta(days=30), embedder=Words(), embedder_name="words")


def test_lexical_store_never_consolidates_a_paraphrase():
    result = memory.run(DATASET, lexical, "lexical")
    assert result.suite == "memory"
    assert result.config == {"store": "lexical"}
    assert result.metrics["duplicates"] == 1.0  # every paraphrase kept twice
    assert result.metrics["wrong_merges"] == 0
    assert {c.category for c in result.cases} == {"recall", "same", "different"}
    assert 0 <= result.metrics["hit@1"] <= result.metrics["hit@5"] <= 1


def test_semantic_store_is_scored_on_the_same_cases():
    a, b = memory.run(DATASET, lexical, "lexical"), memory.run(DATASET, semantic, "semantic")
    assert [c.id for c in a.cases] == [c.id for c in b.cases]
    assert set(a.metrics) == set(b.metrics) >= {"hit@1", "hit@5", "mrr", "duplicates", "wrong_merges"}


def test_a_case_reports_ranks_and_counts_not_texts():
    result = memory.run(DATASET, lexical, "lexical")
    recall = next(c for c in result.cases if c.category == "recall")
    assert set(recall.detail) == {"expected", "got"}
    same = next(c for c in result.cases if c.category == "same")
    assert same.detail == {"expected": "1 record", "got": "2 records"}
