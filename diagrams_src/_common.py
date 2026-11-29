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
    "splines": "ortho",  # right-angle edges; labels use xlabel
    "forcelabels": "true",
    "nodesep": "1.0",
    "ranksep": "1.3",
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


STEP_FILL = "#E8F4FD"
CONTROL_FILL = "#FDECEA"


def step(label: str, fill: str = STEP_FILL) -> Node:
    """Rounded box with the label inside (edges end on the box, not on empty label space)."""
    return Node(
        label,
        shape="box",
        style="rounded,filled",
        fillcolor=fill,
        color="#5B6B7A",
        labelloc="c",
        fixedsize="false",
        width="2.4",
        height="0.9",
        margin="0.2,0.1",
    )
