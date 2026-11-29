"""One request, step by step, with the security layers it crosses."""

from __future__ import annotations

from pathlib import Path

from diagrams.onprem.client import User
from diagrams.programming.framework import FastAPI

from diagrams_src import render_html
from diagrams_src.icons import aws, brand, step
from diagrams_src.model import Diagram, Edge as E, Zone as Z

DIAGRAM = Diagram(
    name="request-flow",
    title="Request flow",
    subtitle="the security layers every request crosses",
    children=(
        aws("user", User, "user", tile="light"),
        aws("bff", FastAPI, "bff", tile="light"),
        Z("orchz", "semi", "orchestrator · semi-trusted", (
            Z("layers", "sg", "security layers", (
                step("jwt", "1 · JWT verify", "issuer · client · scope", control=True),
                step("inp", "2 · input guardrail", "words · injection · content", control=True),
                step("pii", "3 · PII → pseudonyms", "CPF → <CPF_1>", control=True),
                step("out", "8 · output guardrail", "residual PII · regex · words", control=True),
            )),
            step("mread", "4 · memory read", "pseudonymized"),
            step("dispatch", "6 · orchestrator dispatch", "tool / A2A allowlist"),
            step("mwrite", "9 · memory write", "pseudonymized"),
            step("answer", "10 · answer + security trace", "→ bff (SSE)"),
        )),
        Z("llmz", "untrusted", "untrusted: LLM", (brand("llm", "openai", "5 · LLM", "Ollama or external"),)),
        Z("trusted", "trusted", "trusted: real PII", (
            brand("tools", "mcp", "6a · tools-gateway", "scope per tool"),
            brand("vault", "valkey", "vault"),
        )),
        Z("content", "untrusted", "untrusted content", (
            brand("kb", "agentcore", "7 · kb-specialist", "A2A"),
            brand("search", "opensearch", "OpenSearch"),
        )),
    ),
    edges=(
        E("user", "bff"), E("bff", "jwt"), E("jwt", "inp"), E("inp", "pii"), E("pii", "mread"),
        E("mread", "llm", "pseudonymized text only", "danger"),
        E("llm", "dispatch", "tool / A2A request"),
        E("dispatch", "tools", "MCP + JWT"), E("tools", "vault", "resolve"),
        E("dispatch", "kb", "A2A"), E("search", "kb", "untrusted content", "warn dashed"),
        E("tools", "pii", "re-pseudonymized result", "back"),
        E("kb", "pii", "re-pseudonymized result", "warn back"),
        E("llm", "out", "final answer"), E("out", "mwrite"), E("mwrite", "answer"),
    ),
)


def render(out_dir: Path) -> Path:
    return render_html.render(DIAGRAM, out_dir)
