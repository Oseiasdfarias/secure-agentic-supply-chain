"""Diagram model: zones contain nodes, edges connect node ids. Rendering lives in render_html.py."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union

ZONE_KINDS = {"vpc", "private", "sg", "public", "group", "untrusted", "semi", "trusted"}
NODE_KINDS = {"icon", "step", "control"}
EDGE_STYLES = {"danger", "warn", "dashed", "back"}


@dataclass(frozen=True)
class Node:
    id: str
    title: str
    icon: str = ""          # path to a PNG (kind "icon" only)
    sub: str = ""
    badge: str = ""         # lab challenge letter, A-F
    tile: str = "dark"      # "dark" (AWS icons) or "light" (dark logos)
    kind: str = "icon"      # "icon", "step" (process box) or "control" (security layer box)


@dataclass(frozen=True)
class Zone:
    id: str
    kind: str
    label: str
    children: tuple["Item", ...]


Item = Union[Node, Zone]


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    label: str = ""
    style: str = ""         # space-separated tokens from EDGE_STYLES


@dataclass(frozen=True)
class Diagram:
    name: str
    title: str
    subtitle: str
    children: tuple[Item, ...]
    edges: tuple[Edge, ...]
    legend: tuple[str, ...] = field(default=())

    def items(self) -> list[Item]:
        out: list[Item] = []

        def walk(items: tuple[Item, ...]) -> None:
            for it in items:
                out.append(it)
                if isinstance(it, Zone):
                    walk(it.children)

        walk(self.children)
        return out

    def nodes(self) -> dict[str, Node]:
        return {it.id: it for it in self.items() if isinstance(it, Node)}

    def validate(self) -> "Diagram":
        seen: set[str] = set()
        for it in self.items():
            if it.id in seen:
                raise ValueError(f"duplicate id {it.id!r} in {self.name}")
            seen.add(it.id)
            if isinstance(it, Zone) and it.kind not in ZONE_KINDS:
                raise ValueError(f"unknown zone kind {it.kind!r}")
            if isinstance(it, Node) and it.kind not in NODE_KINDS:
                raise ValueError(f"unknown node kind {it.kind!r}")
        nodes = self.nodes()
        for e in self.edges:
            for end in (e.src, e.dst):
                if end not in nodes:
                    raise ValueError(f"unknown node {end!r} in edge {e.src}->{e.dst} of {self.name}")
            bad = set(e.style.split()) - EDGE_STYLES
            if bad:
                raise ValueError(f"unknown edge style {bad} in {e.src}->{e.dst}")
        return self

    def labelled_edges(self) -> set[tuple[str, str, str]]:
        """(source title + sub, target title + sub, label): what a reader sees for each arrow."""
        n = self.nodes()
        name = lambda i: f"{n[i].title} {n[i].sub}".strip()  # noqa: E731
        return {(name(e.src), name(e.dst), e.label) for e in self.edges}

    def to_json(self) -> dict:
        def item(it: Item) -> dict:
            if isinstance(it, Zone):
                return {"type": "zone", "id": it.id, "kind": it.kind, "label": it.label,
                        "children": [item(c) for c in it.children]}
            return {"type": "node", "id": it.id, "kind": it.kind, "title": it.title, "sub": it.sub,
                    "badge": it.badge, "tile": it.tile, "icon": it.icon}

        return {
            "title": self.title, "subtitle": self.subtitle, "legend": list(self.legend),
            "children": [item(c) for c in self.children],
            "edges": [{"src": e.src, "dst": e.dst, "label": e.label, "style": e.style} for e in self.edges],
        }
