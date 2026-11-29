"""Shared look and helpers for the architecture diagrams (dark theme inspired by the AWS lab)."""

from __future__ import annotations

import shutil
from html import escape
from pathlib import Path

from diagrams import Cluster, Diagram, Edge, Node
from diagrams.aws.ml import Bedrock
from diagrams.custom import Custom
from diagrams.generic.compute import Rack

ICONS = Path(__file__).parent / "icons"
TILES = Path(__file__).parent / ".tiles"  # generated, git-ignored

BRANDS = {"agentcore", "keycloak", "opensearch", "valkey", "ollama", "openai", "mcp"}

# --- palette -----------------------------------------------------------------
BG = "#232F3E"        # AWS "squid ink"
FG = "#E6EDF3"        # text
EDGE = "#9FB3C8"      # default edge
PILL = "#33475B"      # edge-label pill fill
DANGER = "#FF7B72"    # data leaving a trust boundary
WARN = "#F0B44C"      # untrusted content
TILE = "#F4F6F8"      # light tile behind dark icons

STEP_FILL = "#2D4B6B"
CONTROL_FILL = "#6B2635"

GRAPH_ATTR: dict[str, str] = {
    "bgcolor": BG,
    "fontcolor": FG,
    "fontname": "Helvetica",
    "fontsize": "16",
    "pad": "0.5",
    "splines": "ortho",  # right-angle edges; labels go in xlabel pills
    "forcelabels": "true",
    "nodesep": "0.9",
    "ranksep": "1.2",
}
NODE_ATTR: dict[str, str] = {"fontcolor": FG, "fontname": "Helvetica", "fontsize": "11"}
EDGE_ATTR: dict[str, str] = {"color": EDGE, "penwidth": "1.4", "arrowsize": "0.7"}

ZONES: dict[str, dict[str, str]] = {
    "vpc": {"style": "dashed,rounded", "color": "#C9D1D9", "bgcolor": BG},
    "private": {"style": "rounded,filled", "color": "#2BB0C0", "bgcolor": "#14414D"},
    "sg": {"style": "rounded,filled", "color": "#E0566B", "bgcolor": "#5E2330"},
    "public": {"style": "rounded,filled", "color": "#7CC36B", "bgcolor": "#2E5A2A"},
    "group": {"style": "rounded,filled", "color": "#5A6B7C", "bgcolor": "#2C3A4A"},
    "untrusted": {"style": "rounded,filled", "color": "#E0566B", "bgcolor": "#4A2230"},
    "semi": {"style": "rounded,filled", "color": "#F0B44C", "bgcolor": "#4A3D22"},
    "trusted": {"style": "rounded,filled", "color": "#7CC36B", "bgcolor": "#24452A"},
}

BADGES = dict(zip("ABCDEF", "ⒶⒷⒸⒹⒺⒻ"))


# --- building blocks -------------------------------------------------------------
def diagram(title: str, out_dir: Path, name: str, direction: str = "LR", fmt: str = "png") -> Diagram:
    out_dir.mkdir(parents=True, exist_ok=True)
    return Diagram(
        title,
        filename=str(out_dir / name),
        show=False,
        outformat=fmt,
        direction=direction,
        graph_attr=GRAPH_ATTR,
        node_attr=NODE_ATTR,
        edge_attr=EDGE_ATTR,
    )


def zone(label: str, kind: str) -> Cluster:
    attrs = {"fontcolor": FG, "fontsize": "12", "labeljust": "l", "penwidth": "1.6", **ZONES[kind]}
    return Cluster(label, graph_attr=attrs)


def badge(letter: str) -> str:
    """Circled letter marking the lab challenge a component belongs to."""
    return f"  {BADGES[letter]}"


def pill(text: str, color: str = EDGE) -> str:
    """HTML label drawn as a small rounded box, like the edge labels of the lab diagram."""
    body = "<br/>".join(escape(line) for line in text.split("\n"))
    return (
        f'<<table border="1" cellborder="0" cellpadding="2" cellspacing="0" style="rounded" '
        f'bgcolor="{PILL}" color="{color}"><tr><td><font point-size="9" color="{FG}">{body}</font></td></tr></table>>'
    )


def edge(text: str = "", color: str = EDGE, dashed: bool = False, **attrs: str) -> Edge:
    if text:
        attrs["xlabel"] = pill(text, color)
    if dashed:
        attrs["style"] = "dashed"
    return Edge(color=color, **attrs)


def tile(icon: Path) -> Path:
    """Copy of `icon` centred on a light rounded tile, so dark logos stay visible on the dark theme."""
    from PIL import Image, ImageDraw  # local import: only needed when rendering

    TILES.mkdir(exist_ok=True)
    out = TILES / f"{icon.parent.name}-{icon.name}"
    if out.exists() and out.stat().st_mtime >= icon.stat().st_mtime:
        return out
    size, pad, radius = 256, 30, 40
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(canvas).rounded_rectangle((0, 0, size - 1, size - 1), radius, fill=TILE)
    logo = Image.open(icon).convert("RGBA")
    logo.thumbnail((size - 2 * pad, size - 2 * pad))
    canvas.alpha_composite(logo, ((size - logo.width) // 2, (size - logo.height) // 2))
    canvas.save(out)
    return out


def light(node_cls: type[Node], label: str) -> Node:
    """A built-in `diagrams` node whose icon is dark, redrawn on a light tile."""
    import diagrams

    icon = Path(diagrams.__file__).parent.parent / node_cls._icon_dir / node_cls._icon
    return Custom(label, str(tile(icon)))


def brand(kind: str, label: str) -> Node:
    """Node with a brand icon from ICONS/<kind>.png (on a light tile), or a fallback node."""
    if kind not in BRANDS:
        raise ValueError(f"unknown brand {kind!r}; expected one of {sorted(BRANDS)}")
    icon = ICONS / f"{kind}.png"
    if icon.exists():
        return Custom(label, str(tile(icon)))
    if kind == "agentcore":  # AgentCore is part of Bedrock: use the official AWS icon
        return Bedrock(label)
    return Rack(label)


def step(label: str, fill: str = STEP_FILL) -> Node:
    """Rounded box with the label inside (edges end on the box, not on empty label space)."""
    return Node(
        label,
        shape="box",
        style="rounded,filled",
        fillcolor=fill,
        color="#8FA3B8",
        fontcolor=FG,
        labelloc="c",
        fixedsize="false",
        width="2.4",
        height="0.9",
        margin="0.2,0.1",
    )


def check_graphviz() -> None:
    """Fail with a clear message when Graphviz is not installed."""
    if shutil.which("dot") is None:
        raise SystemExit("Graphviz 'dot' not found on PATH. Install it: sudo apt install graphviz")
