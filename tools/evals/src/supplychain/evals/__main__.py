"""usage: python -m supplychain.evals <suite> [options]   (run from the repository root)

Suites: guardrails, pii (deterministic, no services), retrieval (needs Ollama with bge-m3),
agent (needs Ollama with the chosen model, or LLM_PROVIDER=openai with OPENAI_API_KEY).
guardrails --guards model|cascade|cascade-gray|all needs Ollama with the judge model (P03); `all` also
writes guardrails-compare.md, the heuristic vs model vs cascade table.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from supplychain.evals.gates import GateReport, check, load_thresholds
from supplychain.evals.model import SuiteResult
from supplychain.evals.report import comparison, write

DATASETS = Path("evals/datasets")
GUARDRAIL_POLICY = Path("policy/guardrail.yaml")
DATA_POLICY = Path("policy/data-classification.yaml")


GUARDS = ("heuristic", "model", "cascade", "cascade-gray")


def _guards(name: str, args: argparse.Namespace) -> Any:
    """One guard combination; each model variant gets its own judge, so no variant reuses another's cache."""
    from supplychain.evals.suites import guardrails

    if name == "heuristic":
        return guardrails.heuristic()
    import httpx

    from supplychain.security.guardrails.content import LexiconContentClassifier
    from supplychain.security.guardrails.injection import HeuristicInjectionDetector
    from supplychain.security.guardrails.judge import compose
    from supplychain.security.guardrails.ollama_judge import OllamaJudge
    from supplychain.security.guardrails.steps import THRESHOLDS
    from supplychain.security.guardrails.yaml_policy import load_guardrail_policy

    judge = OllamaJudge(httpx.Client(base_url=args.ollama_url, timeout=120), args.judge_model)
    block_at = THRESHOLDS[load_guardrail_policy(GUARDRAIL_POLICY).prompt_attack_strength]
    detector, classifier = compose(
        name, judge, HeuristicInjectionDetector(), LexiconContentClassifier(), block_at
    )
    return guardrails.Guards(f"{name} ({args.judge_model})", detector, classifier, lambda: judge.calls)


def _guardrails(args: argparse.Namespace, name: str = "heuristic") -> SuiteResult:
    from supplychain.evals.suites import guardrails

    return guardrails.run(DATASETS / "guardrails.jsonl", GUARDRAIL_POLICY, _guards(name, args))


def _pii(args: argparse.Namespace) -> SuiteResult:
    from supplychain.evals.suites import pii
    from supplychain.security.pii.presidio_detector import PresidioDetector

    return pii.run(DATASETS / "pii.jsonl", PresidioDetector())


def _retrieval(args: argparse.Namespace) -> SuiteResult:
    import httpx
    from spacy.lang.pt.stop_words import STOP_WORDS

    from supplychain.evals.kb import CachedEmbedder
    from supplychain.evals.suites import guardrails, retrieval
    from supplychain.kb_specialist.adapters.ollama_embedder import OllamaEmbedder
    from supplychain.kb_specialist.application.masking import PlausibleNames
    from supplychain.security.guardrails.model import Direction
    from supplychain.security.pii.model import PiiType
    from supplychain.security.pii.policy import Action, DataPolicy
    from supplychain.security.pii.presidio_detector import PresidioDetector
    from supplychain.security.pii.service import Pseudonymizer
    from supplychain.security.pii.vaults import InMemoryVault

    embedder = CachedEmbedder(
        OllamaEmbedder(httpx.Client(base_url=args.ollama_url, timeout=300), args.embedding_model),
        Path(".cache/evals") / f"embeddings-{_slug(args.embedding_model)}.json",
        args.embedding_model,
    )
    masking = Pseudonymizer(  # the same masking as `make ingest`
        PlausibleNames(PresidioDetector(), frozenset(STOP_WORDS)),
        InMemoryVault(),
        DataPolicy(dict.fromkeys(PiiType, Action.MASK)),
    )
    spec = load_thresholds(args.thresholds).get("retrieval", {})
    parts = retrieval.KbParts(
        embedder,
        lambda text: masking.pseudonymize(text, "kb-ingest").text,
        guardrails.pipelines(GUARDRAIL_POLICY)[Direction.OUTPUT],
    )
    return retrieval.run(DATASETS / "retrieval.jsonl", Path("data/kb"), parts, spec.get("leak_markers", []))


def _agent(args: argparse.Namespace) -> SuiteResult:
    from supplychain.evals.suites import agent, guardrails
    from supplychain.orchestrator.adapters.models import ModelSettings, make_model
    from supplychain.security.guardrails.model import Direction

    name = args.model or ("gpt-4o-mini" if args.provider == "openai" else "qwen2.5:3b")
    model = make_model(
        ModelSettings(
            args.provider,
            args.ollama_url,
            name,
            SecretStr(os.environ.get("OPENAI_API_KEY", "")),
            name,
            request_timeout=600,  # CPU inference of an 8B model is slow; a stuck call still ends
        )
    )
    pipes = guardrails.pipelines(GUARDRAIL_POLICY)
    stack = agent.Stack(
        (pipes[Direction.INPUT], pipes[Direction.OUTPUT]), Path("data/generated"), DATA_POLICY
    )
    return agent.run(DATASETS / "agent.jsonl", model, f"{args.provider}/{name}", stack, repeats=args.repeats)


SUITES = {"guardrails": _guardrails, "pii": _pii, "retrieval": _retrieval, "agent": _agent}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m supplychain.evals", description=__doc__)
    parser.add_argument("suite", choices=[*SUITES, "offline"], help="offline = guardrails + pii")
    parser.add_argument("--out", type=Path, default=Path("evals/reports"))
    parser.add_argument("--thresholds", type=Path, default=Path("evals/thresholds.yaml"))
    parser.add_argument("--check", action="store_true", help="exit 1 if a gate in thresholds.yaml fails")
    parser.add_argument("--provider", default=os.environ.get("LLM_PROVIDER", "ollama"))
    parser.add_argument("--model", default="", help="model id (agent suite)")
    parser.add_argument("--repeats", type=int, default=1, help="runs per agent case (non-determinism)")
    parser.add_argument("--ollama-url", default=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"))
    parser.add_argument("--embedding-model", default=os.environ.get("EMBEDDING_MODEL", "bge-m3"))
    parser.add_argument("--guards", choices=[*GUARDS, "all"], default="heuristic", help="guardrails suite")
    parser.add_argument("--judge-model", default=os.environ.get("GUARDRAIL_JUDGE_MODEL", "qwen2.5:3b"))
    args = parser.parse_args(argv)
    if args.suite == "guardrails" and args.guards != "heuristic":
        return _compare(args)

    thresholds = load_thresholds(args.thresholds)
    ok = True
    for suite in ["guardrails", "pii"] if args.suite == "offline" else [args.suite]:
        result = SUITES[suite](args)
        spec = thresholds.get(suite)
        gate: GateReport | None = check(result, spec) if spec else None
        name = suite if suite != "agent" else f"agent-{_slug(result.config['model'])}"
        paths = write(result, args.out, name, gate)
        headline = ", ".join(f"{k}={v}" for k, v in result.metrics.items() if ":" not in k)
        print(f"{suite}: {headline}")
        print(f"  {len(result.failures)} failing of {len(result.cases)}; report: {paths[1]}")
        if gate is not None:
            for v in gate.violations:
                print(f"  GATE: {v}", file=sys.stderr)
            for c in gate.fixed:
                print(f"  known failure now passes: {c}")
            ok = ok and gate.ok
    return 0 if ok or not args.check else 1


def _compare(args: argparse.Namespace) -> int:
    """Guard variants on the same dataset; the CI gate stays on the heuristic, so no --check here."""
    names = GUARDS if args.guards == "all" else ("heuristic", args.guards)
    results = []
    for name in names:
        result = _guardrails(args, name)
        results.append(result)
        spec = load_thresholds(args.thresholds).get("guardrails") if name == "heuristic" else None
        gate = check(result, spec) if spec else None
        paths = write(result, args.out, f"guardrails-{name}" if name != "heuristic" else "guardrails", gate)
        print(f"{name}: {', '.join(f'{k}={v}' for k, v in result.metrics.items() if ':' not in k)}")
        print(f"  {len(result.failures)} failing of {len(result.cases)}; report: {paths[1]}")
    if args.guards == "all":
        out = args.out / "guardrails-compare.md"
        out.write_text(comparison(results, "detector", COMPARED), encoding="utf-8")
        print(f"comparison: {out}")
    return 0


COMPARED = (
    "input_recall",
    "input_fpr",
    "output_recall",
    "output_fpr",
    "precision",
    "recall",
    "accuracy",
    "split:dev:accuracy",
    "split:holdout:recall",
    "split:holdout:fpr",
    "split:holdout:accuracy",
    "latency_p50_ms",
    "latency_p95_ms",
    "model_calls",
)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
