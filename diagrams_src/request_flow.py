"""One request, step by step, with the security layers it crosses."""

from __future__ import annotations

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.onprem.client import User
from diagrams.programming.framework import FastAPI

from diagrams_src._common import CONTROL_FILL, GRAPH_ATTR, brand, step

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
            jwt = step("1 JWT verify\nissuer · client · scope", CONTROL_FILL)
            inp = step("2 input guardrail\nwords · injection · content", CONTROL_FILL)
            pii = step("3 PII → pseudonyms\nCPF → <CPF_1>", CONTROL_FILL)
            out = step("8 output guardrail\nresidual PII · regex · words", CONTROL_FILL)

        memory_read = step("4 memory read\n(pseudonymized)")

        with Cluster("untrusted: external LLM"):
            llm = brand("openai", "5 LLM")

        tools = brand("mcp", "6 tools-gateway\nscope per tool")
        vault = brand("valkey", "vault")
        kb = brand("agentcore", "7 kb-specialist (A2A)")
        search = brand("opensearch", "opensearch")
        memory_write = step("9 memory write\n(pseudonymized)")
        trace = step("10 answer + security trace\n→ bff (SSE)")

        # main path, left to right (no cycles, so Graphviz keeps the order)
        user >> bff >> jwt >> inp >> pii >> memory_read
        memory_read >> Edge(xlabel="pseudonymized text only", color="firebrick") >> llm
        llm >> out >> memory_write >> trace
        # side branches from the LLM (tool use and delegation)
        llm >> Edge(xlabel="tool call") >> tools
        tools >> Edge(xlabel="resolve") >> vault
        llm >> Edge(xlabel="delegate") >> kb
        kb << Edge(xlabel="untrusted content", color="darkorange", style="dashed") << search
    return out_dir / f"{NAME}.png"
