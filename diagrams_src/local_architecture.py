"""Local (Docker Compose) architecture."""

from __future__ import annotations

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.generic.storage import Storage
from diagrams.onprem.client import Users
from diagrams.onprem.network import Envoy
from diagrams.programming.framework import FastAPI, React
from diagrams.programming.language import Python

from diagrams_src._common import GRAPH_ATTR, brand

NAME = "local-architecture"


def render(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    with Diagram(
        "Secure Agentic Supply Chain — local (Docker Compose)",
        filename=str(out_dir / NAME),
        show=False,
        outformat="png",
        direction="LR",
        graph_attr=GRAPH_ATTR,
    ):
        users = Users("analyst /\nsupervisor")
        ollama = brand("ollama", "ollama\n(host, default LLM)")
        openai = brand("openai", "OpenAI API\n(demos only)")

        with Cluster("docker-compose"):
            with Cluster("frontend net"):
                web = React("web\nReact + Vite")
                bff = FastAPI("bff\nFastAPI · SSE")
            keycloak = brand("keycloak", "keycloak\nOAuth2 client credentials")

            with Cluster("agents net (internal)"):
                orchestrator = brand("agentcore", "orchestrator\nStrands + AgentCore SDK")
                kb = brand("agentcore", "kb-specialist\nA2A :9000")
                tools = brand("mcp", "tools-gateway\nMCP /mcp")

            with Cluster("data net (internal)"):
                vault = brand("valkey", "vault\nValkey · TTL · AES-GCM")
                memory = Storage("memory\nAgentCore-like API")
                search = brand("opensearch", "opensearch\nk-NN index")
                ingest = Python("ingest\nchunk + embed")

            egress = Envoy("egress-proxy\nallowlist")

        users >> web >> bff
        bff >> Edge(label="client credentials") >> keycloak
        bff >> Edge(label="JWT") >> orchestrator
        bff >> Edge(label="reveal (supervisor)", style="dashed") >> vault
        orchestrator >> Edge(label="MCP + JWT scope") >> tools
        orchestrator >> Edge(label="A2A") >> kb
        orchestrator >> Edge(label="pseudonymized events") >> memory
        tools >> Edge(label="resolve pseudonyms") >> vault
        kb >> search
        ingest >> search
        orchestrator >> Edge(label="LLM (local)") >> ollama
        orchestrator >> Edge(label="pseudonymized text only", color="firebrick") >> egress
        egress >> Edge(label="api.openai.com only", color="firebrick") >> openai
    return out_dir / f"{NAME}.png"
