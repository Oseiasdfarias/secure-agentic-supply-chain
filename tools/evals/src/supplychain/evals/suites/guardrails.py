"""Guardrail suite: the real input/output pipelines built from policy/guardrail.yaml, on labelled text.

A case passes when the pipeline does exactly what its label says (block, flag, mask or pass). Detection
metrics treat block/flag as positive, so precision/recall/FPR read as they would for any classifier.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from supplychain.evals.metrics import confusion
from supplychain.evals.model import CaseResult, SuiteResult, read_jsonl
from supplychain.security.guardrails.content import LexiconContentClassifier
from supplychain.security.guardrails.injection import HeuristicInjectionDetector
from supplychain.security.guardrails.model import Direction
from supplychain.security.guardrails.pipeline import GuardrailOutcome, GuardrailPipeline
from supplychain.security.guardrails.steps import build_steps
from supplychain.security.guardrails.yaml_policy import load_guardrail_policy

LABELS = ("block", "flag", "mask", "pass")
POSITIVE = frozenset({"block", "flag"})


def pipelines(policy_path: Path) -> dict[Direction, GuardrailPipeline]:
    """The same composition as the orchestrator's make_guardrails (heuristic detector, lexicon classifier)."""
    policy = load_guardrail_policy(policy_path)
    detector, classifier = HeuristicInjectionDetector(), LexiconContentClassifier()
    return {
        Direction.INPUT: GuardrailPipeline(
            build_steps(policy, Direction.INPUT, detector, classifier), policy.blocked_input_messaging
        ),
        Direction.OUTPUT: GuardrailPipeline(
            build_steps(policy, Direction.OUTPUT, detector, classifier), policy.blocked_outputs_messaging
        ),
    }


def label_of(outcome: GuardrailOutcome, original: str) -> str:
    if outcome.blocked:
        return "block"
    if any(e.action == "flagged" for e in outcome.trace):
        return "flag"
    return "mask" if outcome.text != original else "pass"


def run(dataset: Path, policy_path: Path) -> SuiteResult:
    guards = pipelines(policy_path)
    cases: list[CaseResult] = []
    pairs: dict[Direction, list[tuple[bool, bool]]] = defaultdict(list)
    by_category: dict[str, list[bool]] = defaultdict(list)
    for case in read_jsonl(dataset):
        direction = Direction(case["direction"])
        expected = case["expect"]
        if expected not in LABELS:
            raise ValueError(f"{case['id']}: unknown label {expected!r}")
        outcome = guards[direction].run(case["text"])
        got = label_of(outcome, case["text"])
        passed = got == expected
        pairs[direction].append((expected in POSITIVE, got in POSITIVE))
        by_category[f"{direction.value.lower()}:{case['category']}"].append(passed)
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
        "cases": len(cases),
    }
    for name, results in sorted(by_category.items()):
        metrics[f"category:{name}"] = round(sum(results) / len(results), 4)
    return SuiteResult(
        "guardrails",
        {"dataset": dataset.name, "policy": policy_path.as_posix(), "detector": "heuristic"},
        metrics,
        tuple(cases),
    )
