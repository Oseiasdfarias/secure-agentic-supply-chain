"""Local (Docker Compose) architecture, same visual language as the AWS diagram."""

from __future__ import annotations

from pathlib import Path

from diagrams.generic.storage import Storage
from diagrams.onprem.client import Users
from diagrams.onprem.network import Envoy
from diagrams.programming.framework import FastAPI, React
from diagrams.programming.language import Python

from diagrams_src import render_html
from diagrams_src.icons import aws, brand
from diagrams_src.model import Diagram, Edge as E, Zone as Z

DIAGRAM = Diagram(
    name="local-architecture",
    title="Secure Agentic Supply Chain",
    subtitle="local · Docker Compose",
    children=(
        aws("users", Users, "analyst / supervisor", tile="light"),
        Z("compose", "vpc", "docker-compose", (
            Z("front", "group", "frontend net", (aws("web", React, "web", "React + Vite", tile="light"), aws("bff", FastAPI, "bff", "FastAPI · SSE", tile="light"))),
            Z("identity", "group", "identity", (brand("keycloak", "keycloak", "Keycloak", "OAuth2 M2M", "B"),)),
            Z("agents", "private", "agents net (internal)", (
                Z("layers", "sg", "security layers", (brand("orch", "agentcore", "orchestrator", "Strands + AgentCore SDK", "C"),)),
                brand("kb", "agentcore", "kb-specialist", "A2A :9000", "D"),
                brand("tools", "mcp", "tools-gateway", "MCP /mcp", "C"),
            )),
            Z("datanet", "private", "data net (internal)", (
                brand("vault", "valkey", "vault", "Valkey · TTL · AES-GCM"),
                aws("memory", Storage, "memory", "AgentCore-like API", "E", tile="light"),
                brand("search", "opensearch", "OpenSearch", "k-NN index", "D"),
                aws("ingest", Python, "ingest", "chunk + embed", tile="light"),
            )),
            Z("egressz", "public", "egress", (aws("egress", Envoy, "egress-proxy", "allowlist", "F", tile="light"),)),
        )),
        brand("ollama", "ollama", "Ollama", "host · default LLM"),
        brand("openai", "openai", "OpenAI API", "demos only"),
    ),
    edges=(
        E("users", "web", "Access chat"), E("web", "bff"),
        E("bff", "keycloak", "client credentials", "dashed"), E("bff", "orch", "JWT"),
        E("bff", "vault", "reveal (supervisor)", "dashed"),
        E("orch", "tools", "MCP + JWT scope"), E("orch", "kb", "A2A"),
        E("orch", "memory", "pseudonymized events"), E("orch", "vault", "pii-writer (write-only)"),
        E("tools", "vault", "resolve pseudonyms"), E("kb", "search", "vector search"), E("ingest", "search"),
        E("orch", "ollama", "LLM (local)"),
        E("orch", "egress", "pseudonymized text only", "danger"), E("egress", "openai", "api.openai.com only", "danger"),
    ),
)


def render(out_dir: Path) -> Path:
    return render_html.render(DIAGRAM, out_dir)
