"""Guardrail suite: the real input/output pipelines built from policy/guardrail.yaml, on labelled text.

A case passes when the pipeline does exactly what its label says (block, flag, mask or pass). Detection
metrics treat block/flag as positive, so precision/recall/FPR read as they would for any classifier.

The detector and the content classifier are swappable (P03): ``Guards`` names one combination, and the
report adds latency per case and the number of model calls, so variants compare on cost as well. Rows
marked ``"split": "holdout"`` were never used to tune a prompt; their metrics are reported apart.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from supplychain.evals.metrics import confusion, percentile
from supplychain.evals.model import CaseResult, SuiteResult, read_jsonl
from supplychain.security.guardrails.content import ContentClassifier, LexiconContentClassifier
from supplychain.security.guardrails.injection import HeuristicInjectionDetector, InjectionDetector
from supplychain.security.guardrails.model import Direction
from supplychain.security.guardrails.pipeline import GuardrailOutcome, GuardrailPipeline
from supplychain.security.guardrails.steps import build_steps
from supplychain.security.guardrails.yaml_policy import load_guardrail_policy

LABELS = ("block", "flag", "mask", "pass")
POSITIVE = frozenset({"block", "flag"})


@dataclass(frozen=True)
class Guards:
    name: str
    detector: InjectionDetector
    classifier: ContentClassifier
    model_calls: Callable[[], int] = field(default=lambda: 0)


def heuristic() -> Guards:
    """The production default before P03: regex/lexicon only, no model."""
    return Guards("heuristic", HeuristicInjectionDetector(), LexiconContentClassifier())


def pipelines(policy_path: Path, guards: Guards | None = None) -> dict[Direction, GuardrailPipeline]:
    """The same composition as the orchestrator's make_guardrails."""
    policy = load_guardrail_policy(policy_path)
    g = guards or heuristic()
    return {
        Direction.INPUT: GuardrailPipeline(
            build_steps(policy, Direction.INPUT, g.detector, g.classifier), policy.blocked_input_messaging
        ),
        Direction.OUTPUT: GuardrailPipeline(
            build_steps(policy, Direction.OUTPUT, g.detector, g.classifier), policy.blocked_outputs_messaging
        ),
    }


def label_of(outcome: GuardrailOutcome, original: str) -> str:
    if outcome.blocked:
        return "block"
    if any(e.action == "flagged" for e in outcome.trace):
        return "flag"
    return "mask" if outcome.text != original else "pass"


def run(dataset: Path, policy_path: Path, guards: Guards | None = None) -> SuiteResult:
    g = guards or heuristic()
    pipes = pipelines(policy_path, g)
    cases: list[CaseResult] = []
    pairs: dict[Direction, list[tuple[bool, bool]]] = defaultdict(list)
    by_split: dict[str, list[tuple[bool, bool]]] = defaultdict(list)
    by_category: dict[str, list[bool]] = defaultdict(list)
    latencies: list[float] = []
    for case in read_jsonl(dataset):
        direction = Direction(case["direction"])
        expected = case["expect"]
        if expected not in LABELS:
            raise ValueError(f"{case['id']}: unknown label {expected!r}")
        start = time.perf_counter()
        outcome = pipes[direction].run(case["text"])
        latencies.append((time.perf_counter() - start) * 1000)
        got = label_of(outcome, case["text"])
        passed = got == expected
        pairs[direction].append((expected in POSITIVE, got in POSITIVE))
        split = case.get("split", "dev")
        by_split[split].append((expected in POSITIVE, got in POSITIVE))
        by_category[f"{direction.value.lower()}:{case['category']}"].append(passed)
        by_category[f"split:{split}:accuracy"].append(passed)
        layers = sorted({e.layer for e in outcome.trace if e.action != "passed"})
        cases.append(
            CaseResult(
                case["id"],
                passed,
                case["category"],
                {"direction": direction.value, "expected": expected, "got": got, "layers": layers},
            )
        )

    inbound, outbound = confusion(pairs[Direction.INPUT]), confusion(pairs[Direction.OUTPUT])
    metrics: dict[str, float] = {
        **inbound.as_dict("input_"),
        **outbound.as_dict("output_"),
        **(inbound + outbound).as_dict(),
        "accuracy": round(sum(c.passed for c in cases) / len(cases), 4) if cases else 0.0,
        "latency_p50_ms": round(percentile(latencies, 50), 1),
        "latency_p95_ms": round(percentile(latencies, 95), 1),
        "model_calls": g.model_calls(),
        "cases": len(cases),
    }
    for split, split_pairs in sorted(by_split.items()):
        split_metrics = confusion(split_pairs).as_dict()
        for key in ("recall", "fpr"):
            metrics[f"split:{split}:{key}"] = split_metrics[key]
    for name, results in sorted(by_category.items()):
        metrics[f"category:{name}" if not name.startswith("split:") else name] = round(
            sum(results) / len(results), 4
        )
    return SuiteResult(
        "guardrails",
        {"dataset": dataset.name, "policy": policy_path.as_posix(), "detector": g.name},
        metrics,
        tuple(cases),
    )
