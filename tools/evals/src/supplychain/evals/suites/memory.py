"""Memory suite (P08): long-term recall and consolidation, scored on the real SQLite store.

A profile is the facts extracted from earlier sessions, each saved on its own (one save per session); a
recall case asks a later question and scores the rank of the fact that answers it among the TOP_K the agent
would see. A consolidation case saves two facts in two sessions and counts the records: a paraphrase should
leave one (else a duplicate), two facts about different things must leave two (else a wrong merge, the
dangerous error: a fact is lost). Extraction (the model) is not in the loop: this measures the store.
Reports carry ranks and counts, not the facts.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from supplychain.evals.model import CaseResult, SuiteResult, read_jsonl
from supplychain.orchestrator.application.memory import TOP_K, MemoryRecord, MemoryStore, Strategy, namespace

ACTOR = "evals-client"
START = datetime(2026, 12, 1, tzinfo=UTC)
StoreFactory = Callable[[Path], MemoryStore]


def _ns() -> str:
    return namespace(Strategy.SEMANTIC, ACTOR, "")


def _save(store: MemoryStore, facts: list[str]) -> None:
    for day, fact in enumerate(facts):  # one session per fact, in order
        store.save_records([MemoryRecord(_ns(), Strategy.SEMANTIC, fact, START + timedelta(days=day))])


def _recall(store: MemoryStore, facts: list[str], case: dict[str, Any]) -> tuple[CaseResult, int]:
    got = [r.content for r in store.retrieve_records(_ns(), case["question"], TOP_K)]
    expected = facts[case["expected"]]
    rank = got.index(expected) + 1 if expected in got else 0
    detail = {"expected": "rank 1", "got": f"rank {rank}" if rank else f"not in top {TOP_K}"}
    return CaseResult(case["id"], rank == 1, "recall", detail), rank


def _consolidate(store: MemoryStore, case: dict[str, Any]) -> tuple[CaseResult, int]:
    _save(store, case["facts"])
    count = len(store.retrieve_records(_ns(), "", 10))
    want = 1 if case["same"] else len(case["facts"])
    detail = {"expected": _records(want), "got": _records(count)}
    return CaseResult(case["id"], count == want, "same" if case["same"] else "different", detail), count


def _records(n: int) -> str:
    return f"{n} record" + ("s" if n != 1 else "")


def run(dataset: Path, make_store: StoreFactory, name: str) -> SuiteResult:
    cases = list(read_jsonl(dataset))
    profiles = {c["id"]: c["facts"] for c in cases if c["kind"] == "profile"}
    results: list[CaseResult] = []
    ranks: list[int] = []
    duplicates = wrong_merges = same = different = 0
    with tempfile.TemporaryDirectory() as tmp:
        stores: dict[str, MemoryStore] = {}
        for pid, facts in profiles.items():
            stores[pid] = make_store(Path(tmp) / f"{pid}.sqlite3")
            _save(stores[pid], facts)
        for case in cases:
            if case["kind"] == "recall":
                result, rank = _recall(stores[case["profile"]], profiles[case["profile"]], case)
                ranks.append(rank)
            elif case["kind"] == "consolidate":
                result, count = _consolidate(make_store(Path(tmp) / f"{case['id']}.sqlite3"), case)
                if case["same"]:
                    same += 1
                    duplicates += count > 1
                else:
                    different += 1
                    wrong_merges += count < len(case["facts"])
            else:
                continue
            results.append(result)
    n = len(ranks) or 1
    consolidation = [r for r in results if r.category != "recall"]
    metrics = {
        "hit@1": round(sum(r == 1 for r in ranks) / n, 4),
        f"hit@{TOP_K}": round(sum(r > 0 for r in ranks) / n, 4),
        "mrr": round(sum(1 / r for r in ranks if r) / n, 4),
        "duplicates": round(duplicates / (same or 1), 4),
        "wrong_merges": wrong_merges,
        "consolidation_accuracy": round(sum(r.passed for r in consolidation) / (len(consolidation) or 1), 4),
    }
    return SuiteResult("memory", {"store": name}, metrics, tuple(results))
