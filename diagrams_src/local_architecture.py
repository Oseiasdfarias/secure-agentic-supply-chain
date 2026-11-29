"""Local (Docker Compose) architecture, same visual language as the AWS diagram."""

from __future__ import annotations

from pathlib import Path

from diagrams.generic.storage import Storage
from diagrams.onprem.client import Users
from diagrams.onprem.network import Envoy
from diagrams.programming.framework import FastAPI, React
from diagrams.programming.language import Python

from diagrams_src._common import DANGER, badge, brand, diagram, edge, light, zone

NAME = "local-architecture"


def render(out_dir: Path, fmt: str = "png") -> Path:
    with diagram("Secure Agentic Supply Chain — local (Docker Compose)", out_dir, NAME, fmt=fmt):
        users = light(Users, "analyst /\nsupervisor")

        with zone("docker-compose", "vpc"):
            with zone("frontend net", "group"):
                web = React("web\n(React + Vite)")
                bff = FastAPI("bff\n(FastAPI · SSE)")
            with zone("identity", "group"):
                keycloak = brand("keycloak", "Keycloak\n(OAuth2 M2M)" + badge("B"))

            with zone("agents net (internal)", "private"):
                with zone("security layers", "sg"):
                    orchestrator = brand("agentcore", "orchestrator\n(Strands + AgentCore SDK)" + badge("C"))
                kb = brand("agentcore", "kb-specialist\n(A2A :9000)" + badge("D"))
                tools = brand("mcp", "tools-gateway\n(MCP /mcp)" + badge("C"))

            with zone("data net (internal)", "private"):
                vault = brand("valkey", "vault\n(Valkey · TTL · AES-GCM)")
                memory = light(Storage, "memory\n(AgentCore-like API)" + badge("E"))
                search = brand("opensearch", "OpenSearch\n(k-NN index)" + badge("D"))
                ingest = Python("ingest\n(chunk + embed)")

            with zone("egress", "public"):
                egress = Envoy("egress-proxy\n(allowlist)" + badge("F"))

        ollama = brand("ollama", "Ollama\n(host, default LLM)")
        openai = brand("openai", "OpenAI API\n(demos only)")

        users >> edge("Access chat") >> web >> bff
        bff >> edge("client credentials", dashed=True) >> keycloak
        bff >> edge("JWT") >> orchestrator
        bff >> edge("reveal (supervisor)", dashed=True) >> vault
        orchestrator >> edge("MCP + JWT scope") >> tools
        orchestrator >> edge("A2A") >> kb
        orchestrator >> edge("pseudonymized events") >> memory
        orchestrator >> edge("pii-writer (write-only)") >> vault
        tools >> edge("resolve pseudonyms") >> vault
        kb >> edge("vector search") >> search
        ingest >> search
        orchestrator >> edge("LLM (local)") >> ollama
        orchestrator >> edge("pseudonymized text only", DANGER) >> egress
        egress >> edge("api.openai.com only", DANGER) >> openai
    return out_dir / f"{NAME}.{fmt}"
