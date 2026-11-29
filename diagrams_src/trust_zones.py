"""Trust zones: where real PII may exist and what crosses each boundary."""

from __future__ import annotations

from pathlib import Path

from diagrams.aws.management import CloudwatchLogs
from diagrams.generic.storage import Storage
from diagrams.onprem.client import User
from diagrams.programming.flowchart import Document
from diagrams.programming.framework import FastAPI

from diagrams_src import render_html
from diagrams_src.icons import aws, brand
from diagrams_src.model import Diagram, Edge as E, Zone as Z

DIAGRAM = Diagram(
    name="trust-zones",
    title="Trust zones",
    subtitle="where real personal data may exist",
    children=(
        Z("untrusted", "untrusted", "untrusted", (
            aws("user_input", User, "user input", tile="light"),
            aws("docs", Document, "RAG documents", "may be poisoned", tile="light"),
            brand("llm", "openai", "LLM", "Ollama or external"),
        )),
        Z("semi", "semi", "semi-trusted · pseudonyms only after step 3", (
            brand("orch", "agentcore", "orchestrator"),
            brand("kb", "agentcore", "kb-specialist"),
            aws("memory", Storage, "memory", tile="light"),
            aws("logs", CloudwatchLogs, "logs"),
        )),
        Z("trusted", "trusted", "trusted · real PII", (
            aws("bff", FastAPI, "bff", "reveal", tile="light"),
            brand("tools", "mcp", "tools-gateway"),
            brand("vault", "valkey", "vault"),
            aws("data", Storage, "business data", tile="light"),
        )),
    ),
    edges=(
        E("user_input", "orch", "raw text: real PII until step 3", "danger"),
        E("docs", "kb", "untrusted content", "warn dashed"),
        E("orch", "llm", "pseudonym <CPF_1>", "danger"),
        E("orch", "memory", "pseudonym <CPF_1>"), E("orch", "logs", "anonymized"), E("orch", "kb", "A2A"),
        E("orch", "vault", "pii-writer (write-only)"), E("orch", "tools", "pseudonym <CPF_1>"),
        E("tools", "orch", "pseudonymized result", "back"),
        E("tools", "data", "real value"), E("tools", "vault", "real value (AES-GCM)"),
        E("bff", "vault", "real value · supervisor only", "dashed"),
    ),
)


def render(out_dir: Path) -> Path:
    return render_html.render(DIAGRAM, out_dir)
