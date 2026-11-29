"""Trust zones: where real PII may exist and what crosses each boundary."""

from __future__ import annotations

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.management import CloudwatchLogs
from diagrams.generic.storage import Storage
from diagrams.onprem.client import User
from diagrams.programming.framework import FastAPI
from diagrams.programming.flowchart import Document

from diagrams_src._common import GRAPH_ATTR, brand

NAME = "trust-zones"


def render(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    with Diagram(
        "Trust zones — real PII vs pseudonyms",
        filename=str(out_dir / NAME),
        show=False,
        outformat="png",
        direction="LR",
        graph_attr=GRAPH_ATTR,
    ):
        with Cluster("untrusted"):
            user_input = User("user input")
            docs = Document("RAG documents\n(may be poisoned)")
            llm = brand("openai", "external LLM")

        with Cluster("semi-trusted: pseudonyms only"):
            orchestrator = brand("agentcore", "orchestrator")
            kb = brand("agentcore", "kb-specialist")
            memory = Storage("memory")
            logs = CloudwatchLogs("logs")

        with Cluster("trusted: real PII"):
            bff = FastAPI("bff (reveal)")
            tools = brand("mcp", "tools-gateway")
            vault = brand("valkey", "vault")
            data = Storage("business data")

        user_input >> Edge(xlabel="raw text → guardrails") >> orchestrator
        docs >> Edge(xlabel="untrusted content", style="dashed") >> kb
        orchestrator >> Edge(xlabel="pseudonym <CPF_1>", color="firebrick") >> llm
        orchestrator >> Edge(xlabel="pseudonym <CPF_1>") >> memory
        orchestrator >> Edge(xlabel="anonymized") >> logs
        orchestrator >> Edge(xlabel="pseudonym <CPF_1>") >> tools
        tools >> Edge(xlabel="real value") >> data
        tools >> Edge(xlabel="real value (AES-GCM)") >> vault
        bff >> Edge(xlabel="real value\n(supervisor only)", style="dashed") >> vault
        orchestrator >> Edge(xlabel="A2A") >> kb
    return out_dir / f"{NAME}.png"
