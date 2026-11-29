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
        bff >> Edge(labeldistance="3.5", labelangle="25", taillabel="client credentials") >> keycloak
        bff >> Edge(labeldistance="3.5", labelangle="25", taillabel="JWT") >> orchestrator
        bff >> Edge(labeldistance="3.5", labelangle="25", taillabel="reveal (supervisor)", style="dashed") >> vault
        orchestrator >> Edge(labeldistance="3.5", labelangle="25", taillabel="MCP + JWT scope") >> tools
        orchestrator >> Edge(labeldistance="3.5", labelangle="25", taillabel="A2A") >> kb
        orchestrator >> Edge(labeldistance="3.5", labelangle="25", taillabel="pseudonymized events") >> memory
        tools >> Edge(labeldistance="3.5", labelangle="25", taillabel="resolve pseudonyms") >> vault
        kb >> search
        ingest >> search
        orchestrator >> Edge(labeldistance="3.5", labelangle="25", taillabel="LLM (local)") >> ollama
        orchestrator >> Edge(labeldistance="3.5", labelangle="25", taillabel="pseudonymized text only", color="firebrick") >> egress
        egress >> Edge(labeldistance="3.5", labelangle="25", taillabel="api.openai.com only", color="firebrick") >> openai
    return out_dir / f"{NAME}.png"
