"""Icon lookup: AWS/generic icons from the `diagrams` package, brand logos from icons/."""

from __future__ import annotations

from pathlib import Path

import diagrams
from diagrams.aws.ml import Bedrock
from diagrams.generic.compute import Rack

from diagrams_src.model import Node

BRAND_DIR = Path(__file__).parent / "icons"
BRANDS = {"agentcore", "keycloak", "opensearch", "valkey", "ollama", "openai", "mcp"}
_RESOURCES = Path(diagrams.__file__).parent.parent


def icon_of(node_cls: type) -> str:
    """Path of the PNG that a `diagrams` node class uses."""
    return str(_RESOURCES / node_cls._icon_dir / node_cls._icon)


def aws(id: str, node_cls: type, title: str, sub: str = "", badge: str = "", tile: str = "dark") -> Node:
    return Node(id, title, icon_of(node_cls), sub, badge, tile)


def brand(id: str, kind: str, title: str, sub: str = "", badge: str = "") -> Node:
    """Brand logo on a light tile; AgentCore falls back to the AWS Bedrock icon, others to a generic one."""
    if kind not in BRANDS:
        raise ValueError(f"unknown brand {kind!r}; expected one of {sorted(BRANDS)}")
    path = BRAND_DIR / f"{kind}.png"
    if path.exists():
        return Node(id, title, str(path), sub, badge, tile="light")
    if kind == "agentcore":
        return Node(id, title, icon_of(Bedrock), sub, badge)
    return Node(id, title, icon_of(Rack), sub, badge, tile="light")


def step(id: str, title: str, sub: str = "", control: bool = False) -> Node:
    """Process box (no icon); `control=True` marks a security control."""
    return Node(id, title, sub=sub, kind="control" if control else "step")
