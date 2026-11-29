"""Shared helpers for the architecture diagrams."""

from __future__ import annotations

import shutil
from pathlib import Path

from diagrams import Node
from diagrams.aws.ml import Bedrock
from diagrams.custom import Custom
from diagrams.generic.compute import Rack

ICONS = Path(__file__).parent / "icons"

BRANDS = {"agentcore", "keycloak", "opensearch", "valkey", "ollama", "openai", "mcp"}

GRAPH_ATTR: dict[str, str] = {
    "fontsize": "14",
    "pad": "0.4",
    "splines": "spline",  # ortho edges cannot carry labels
    "nodesep": "0.6",
    "ranksep": "0.9",
}


def brand(kind: str, label: str) -> Node:
    """Node with a brand icon from ICONS/<kind>.png, or a generic node if the icon is missing."""
    if kind not in BRANDS:
        raise ValueError(f"unknown brand {kind!r}; expected one of {sorted(BRANDS)}")
    icon = ICONS / f"{kind}.png"
    if icon.exists():
        return Custom(label, str(icon))
    if kind == "agentcore":  # AgentCore is part of Bedrock: use the official AWS icon
        return Bedrock(label)
    return Rack(label)


def check_graphviz() -> None:
    """Fail with a clear message when Graphviz is not installed."""
    if shutil.which("dot") is None:
        raise SystemExit("Graphviz 'dot' not found on PATH. Install it: sudo apt install graphviz")
