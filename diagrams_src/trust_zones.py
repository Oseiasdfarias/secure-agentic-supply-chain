"""Trust zones: where real PII may exist and what crosses each boundary."""

from __future__ import annotations

from pathlib import Path

from diagrams.aws.management import CloudwatchLogs
from diagrams.generic.storage import Storage
from diagrams.onprem.client import User
from diagrams.programming.framework import FastAPI
from diagrams.programming.flowchart import Document

from diagrams_src._common import DANGER, WARN, brand, diagram, edge, light, zone

NAME = "trust-zones"


def render(out_dir: Path, fmt: str = "png") -> Path:
    with diagram("Trust zones — real PII vs pseudonyms", out_dir, NAME, fmt=fmt):
        with zone("untrusted", "untrusted"):
            user_input = light(User, "user input")
            docs = Document("RAG documents\n(may be poisoned)")
            llm = brand("openai", "LLM\n(Ollama or external)")

        with zone("semi-trusted: pseudonyms only (after step 3)", "semi"):
            orchestrator = brand("agentcore", "orchestrator")
            kb = brand("agentcore", "kb-specialist")
            memory = light(Storage, "memory")
            logs = CloudwatchLogs("logs")

        with zone("trusted: real PII", "trusted"):
            bff = FastAPI("bff (reveal)")
            tools = brand("mcp", "tools-gateway")
            vault = brand("valkey", "vault")
            data = light(Storage, "business data")

        user_input >> edge("raw text: real PII until step 3", DANGER) >> orchestrator
        docs >> edge("untrusted content", WARN, dashed=True) >> kb
        orchestrator >> edge("pseudonym <CPF_1>", DANGER) >> llm
        orchestrator >> edge("pseudonym <CPF_1>") >> memory
        orchestrator >> edge("anonymized") >> logs
        orchestrator >> edge("A2A") >> kb
        orchestrator >> edge("pii-writer (write-only)") >> vault
        orchestrator >> edge("pseudonym <CPF_1>") >> tools
        tools >> edge("pseudonymized result") >> orchestrator
        tools >> edge("real value") >> data
        tools >> edge("real value (AES-GCM)") >> vault
        bff >> edge("real value\n(supervisor only)", dashed=True) >> vault
    return out_dir / f"{NAME}.{fmt}"
