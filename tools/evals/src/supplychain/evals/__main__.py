"""usage: python -m supplychain.evals <suite> [options]   (run from the repository root)

Suites: guardrails, pii (deterministic, no services), retrieval (needs Ollama with bge-m3),
agent (needs Ollama with the chosen model, or LLM_PROVIDER=openai with OPENAI_API_KEY),
memory (needs Ollama with bge-m3; runs the lexical store too and writes memory-compare.md, P08).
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


def _retrieval(args: argparse.Namespace, variant: str = "hybrid") -> SuiteResult:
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
    reranker = None
    if variant == "rerank":
        from supplychain.kb_specialist.adapters.llm_reranker import OllamaListwiseReranker

        client = httpx.Client(base_url=args.ollama_url, timeout=300)
        reranker = OllamaListwiseReranker(client, args.reranker_model)
    return retrieval.run(
        DATASETS / "retrieval.jsonl",
        Path("data/kb"),
        parts,
        spec.get("leak_markers", []),
        variant=variant,
        reranker=reranker,
    )


def _memory_store(args: argparse.Namespace, semantic: bool) -> Any:
    """A factory of real SQLite stores; semantic ones embed through the on-disk cache, like retrieval."""
    from datetime import timedelta

    import httpx

    from supplychain.evals.kb import CachedEmbedder
    from supplychain.orchestrator.adapters.ollama_embedder import OllamaEmbedder
    from supplychain.orchestrator.adapters.sqlite_memory import SqliteMemoryStore

    embedder = None
    if semantic:
        embedder = CachedEmbedder(
            OllamaEmbedder(httpx.Client(base_url=args.ollama_url, timeout=300), args.embedding_model),
            Path(".cache/evals") / f"embeddings-{_slug(args.embedding_model)}.json",
            args.embedding_model,
        )

    def make(path: Path) -> Any:
        name = args.embedding_model if semantic else ""
        return SqliteMemoryStore(path, "evals", timedelta(days=30), embedder=embedder, embedder_name=name)

    return make


def _memory(args: argparse.Namespace, semantic: bool = True) -> SuiteResult:
    from supplychain.evals.suites import memory

    name = f"semantic ({args.embedding_model})" if semantic else "lexical"
    return memory.run(DATASETS / "memory.jsonl", _memory_store(args, semantic), name)


def _memory_lexical(args: argparse.Namespace) -> None:
    """P08: the store before embeddings, on the same cases, side by side with the semantic one."""
    lexical = _memory(args, semantic=False)
    write(lexical, args.out, "memory-lexical", None)
    semantic = _memory(args)
    out = args.out / "memory-compare.md"
    out.write_text(comparison([lexical, semantic], "store", MEMORY_COMPARED), encoding="utf-8")
    print(f"lexical: {', '.join(f'{k}={v}' for k, v in lexical.metrics.items())}")
    print(f"comparison: {out}")


MEMORY_COMPARED = ("hit@1", "hit@5", "mrr", "duplicates", "wrong_merges", "consolidation_accuracy")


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
    on_case = _langfuse_scores(args) if args.trace else None
    return agent.run(
        DATASETS / "agent.jsonl",
        model,
        f"{args.provider}/{name}",
        stack,
        agent.RunOptions(args.repeats, on_case),
    )


def _dotenv(path: Path = Path(".env")) -> dict[str, str]:
    """KEY=value lines of .env (make does not export them), overridden by the real environment."""
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values | {
        k: v for k, v in os.environ.items() if k in values or k.startswith(("OTEL_", "LANGFUSE_"))
    }


def _langfuse_scores(args: argparse.Namespace) -> Any:
    """--trace: export every case's spans to Langfuse and attach its checks as scores (P02)."""
    import httpx

    from supplychain.evals.langfuse import LangfuseScores
    from supplychain.security.telemetry import TelemetrySettings, setup_tracing

    env = _dotenv()
    public, secret = env.get("LANGFUSE_PUBLIC_KEY", ""), env.get("LANGFUSE_SECRET_KEY", "")
    if not (public and secret):
        raise SystemExit("--trace needs LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY (scripts/init-env.sh)")
    settings = TelemetrySettings(
        endpoint=env.get("OTEL_EXPORTER_OTLP_ENDPOINT") or f"{args.langfuse_url}/api/public/otel",
        langfuse_public_key=public,
        langfuse_secret_key=secret,
        content=env.get("TRACE_CONTENT", "off"),
    )
    provider = setup_tracing("evals", settings)
    scores = LangfuseScores(httpx.Client(base_url=args.langfuse_url, timeout=10), public, secret)

    def on_case(trace_id: str, case: Any) -> None:
        scores.post_case(trace_id, case)
        if provider is not None:
            provider.force_flush()  # the trace must exist before anyone looks at its scores

    return on_case


SUITES = {
    "guardrails": _guardrails,
    "pii": _pii,
    "retrieval": _retrieval,
    "agent": _agent,
    "memory": _memory,
}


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
    parser.add_argument(
        "--retrievers", default="hybrid", help="retrieval suite: knn, hybrid, rerank, or all (a comparison)"
    )
    parser.add_argument("--reranker-model", default=os.environ.get("KB_RERANKER_MODEL") or "qwen2.5:3b")
    parser.add_argument("--trace", action="store_true", help="agent suite: traces and scores to Langfuse")
    parser.add_argument("--langfuse-url", default=os.environ.get("LANGFUSE_URL", "http://localhost:3100"))
    args = parser.parse_args(argv)
    if args.suite == "guardrails" and args.guards != "heuristic":
        return _compare(args)
    if args.suite == "retrieval" and args.retrievers != "hybrid":
        return _compare_retrievers(args)

    if args.suite == "memory":
        _memory_lexical(args)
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


def _compare_retrievers(args: argparse.Namespace) -> int:
    """P09: each retriever on the same data; the gate (and retrieval.md) stays on the default, hybrid."""
    from supplychain.evals.suites.retrieval import RETRIEVERS

    names = RETRIEVERS if args.retrievers == "all" else tuple(args.retrievers.split(","))
    results = []
    for name in names:
        result = _retrieval(args, name)
        results.append(result)
        paths = write(result, args.out, f"retrieval-{name}", None)
        print(f"{name}: {', '.join(f'{k}={v}' for k, v in result.metrics.items() if ':' not in k)}")
        print(f"  {len(result.failures)} failing of {len(result.cases)}; report: {paths[1]}")
    if len(results) > 1:
        out = args.out / "retrieval-compare.md"
        out.write_text(comparison(results, "retriever", RETRIEVAL_COMPARED), encoding="utf-8")
        print(f"comparison: {out}")
    return 0


RETRIEVAL_COMPARED = (
    "hit@1",
    "hit@4",
    "mrr",
    "answerable@4",
    "leaks",
    "latency_p50_s",
    "latency_p95_s",
)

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
