"""One request, step by step, with the security layers it crosses."""

from __future__ import annotations

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.onprem.client import User
from diagrams.programming.framework import FastAPI
from diagrams.programming.flowchart import Action, Decision

from diagrams_src._common import GRAPH_ATTR, brand

NAME = "request-flow"


def render(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    with Diagram(
        "Request flow — security layers",
        filename=str(out_dir / NAME),
        show=False,
        outformat="png",
        direction="LR",
        graph_attr=GRAPH_ATTR,
    ):
        user = User("user")
        bff = FastAPI("bff")

        with Cluster("security layers (orchestrator)"):
            jwt = Decision("1 JWT verify\nissuer · client · scope")
            inp = Action("2 input guardrail\nwords · injection · content")
            pii = Action("3 PII → pseudonyms\nCPF → <CPF_1>")
            out = Action("8 output guardrail\nresidual PII · regex · words")

        memory_read = Action("4 memory read\n(pseudonymized)")

        with Cluster("untrusted: external LLM"):
            llm = brand("openai", "5 LLM")

        tools = brand("mcp", "6 tools-gateway\nscope per tool")
        vault = brand("valkey", "vault")
        kb = brand("agentcore", "7 kb-specialist (A2A)")
        search = brand("opensearch", "opensearch")
        memory_write = Action("9 memory write\n(pseudonymized)")
        trace = Action("10 answer + security trace\n→ bff (SSE)")

        # main path, left to right (no cycles, so Graphviz keeps the order)
        user >> bff >> jwt >> inp >> pii >> memory_read
        memory_read >> Edge(label="pseudonymized text only", color="firebrick") >> llm
        llm >> out >> memory_write >> trace
        # side branches from the LLM (tool use and delegation)
        llm >> Edge(label="tool call") >> tools
        tools >> Edge(label="resolve / re-pseudonymize") >> vault
        llm >> Edge(label="delegate") >> kb
        kb >> Edge(label="retrieve") >> search
        search >> Edge(label="untrusted content", color="darkorange", style="dashed", constraint="false") >> kb
    return out_dir / f"{NAME}.png"
