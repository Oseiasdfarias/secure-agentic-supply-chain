"""The HTML diagrams (site/diagrams/) must tell the security story the code implements, in both languages."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS = ROOT / "site" / "diagrams"
NAMES = sorted(p.stem for p in DIAGRAMS.glob("*.html") if "." not in p.stem)
TOKEN = re.compile(r"\{\{(?:icon|logo|diagram):[a-z0-9/_-]+\}\}")


class _Nodes(HTMLParser):
    """Each node's name, with the zone kinds (user, private, danger…) it sits inside."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str | None] = []  # zone kind per open <div>, None when the div is not a zone
        self.nodes: list[tuple[str, tuple[str, ...]]] = []
        self._in_name = False

    def handle_starttag(self, tag, attrs):
        if tag != "div":
            return
        classes = (dict(attrs).get("class") or "").split()
        self.stack.append(classes[1] if classes[:1] == ["dg-zone"] and len(classes) > 1 else None)
        self._in_name = "dg-name" in classes

    def handle_endtag(self, tag):
        if tag == "div" and self.stack:
            self.stack.pop()
            self._in_name = False

    def handle_data(self, data):
        if self._in_name and data.strip():
            self.nodes.append((data.strip(), tuple(z for z in self.stack if z)))


def nodes(name: str, lang: str = "") -> list[tuple[str, tuple[str, ...]]]:
    parser = _Nodes()
    parser.feed((DIAGRAMS / f"{name}{lang}.html").read_text())
    return parser.nodes


def zones_of(name: str, node: str) -> tuple[str, ...]:
    return next(zones for n, zones in nodes(name) if n == node)


def test_there_are_diagrams():
    assert {"glance", "request-flow", "local-architecture", "aws-architecture", "trust-zones"} <= set(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_every_diagram_has_a_portuguese_twin_with_the_same_components(name):
    english = (DIAGRAMS / f"{name}.html").read_text()
    portuguese = (DIAGRAMS / f"{name}.pt-BR.html").read_text()
    assert TOKEN.findall(portuguese) == TOKEN.findall(english)  # same icons, in the same order
    assert len(nodes(name, ".pt-BR")) == len(nodes(name))
    assert [z for _, z in nodes(name, ".pt-BR")] == [z for _, z in nodes(name)]  # same zones


def test_request_flow_pseudonymizes_before_the_model_and_guards_both_ends():
    steps = [n for n, _ in nodes("request-flow")]
    order = ["Token check", "Input guardrail", "Pseudonymize", "Agent loop (LLM)", "Output guardrail"]
    assert [steps.index(s) for s in order] == sorted(steps.index(s) for s in order)


def test_the_llm_is_untrusted_and_real_values_stay_in_the_trusted_zone():
    assert zones_of("trust-zones", "LLM") == ("danger",)
    assert zones_of("trust-zones", "Vault") == ("private",)
    assert zones_of("trust-zones", "Supervisor's reveal") == ("private",)


def test_the_only_way_out_is_the_egress_proxy():
    assert zones_of("local-architecture", "Egress proxy") == ("danger",)
    for inside in ("Orchestrator", "Tools gateway", "Pseudonym vault", "Memory"):
        assert "private" in zones_of("local-architecture", inside), inside
    assert zones_of("local-architecture", "Ollama (host)") == ()  # outside, past the proxy


def test_the_specialist_has_one_read_only_tool():
    assert "agents" in zones_of("agents", "search_knowledge_base")
    assert "its only tool · read-only" in (DIAGRAMS / "agents.html").read_text()
