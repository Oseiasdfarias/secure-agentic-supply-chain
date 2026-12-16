"""The diagrams (site/diagrams/*.mmd and the AWS draw.io file) must tell the security story the code
implements, in both languages. A small parser reads the Mermaid subset they use."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS = ROOT / "site" / "diagrams"
NAMES = sorted(p.stem for p in DIAGRAMS.glob("*.mmd") if "." not in p.stem)
FLOWCHARTS = [n for n in NAMES if (DIAGRAMS / f"{n}.mmd").read_text().count("flowchart ")]
AWS = ROOT / "docs" / "diagrams" / "aws-architecture.drawio"

NODE = re.compile(r"^\s*([A-Za-z_]\w*)\s*(?:\[\(|\(\[|\[|\(|\{)\"(.*?)\"")
SUBGRAPH = re.compile(r"^\s*subgraph\s+(\w+)\[\"(.*?)\"\]")
EDGE = re.compile(r"([A-Za-z_]\w*)\s*(?:-->|-\.->)\s*(?:\|\"([^\"]*)\"\|\s*)?(?=([A-Za-z_]\w*))")
MESSAGE = re.compile(r"^\s*(\w+)\s*-{1,2}>>\s*(\w+)\s*:\s*(.*)$")
NOTE = re.compile(r"^\s*Note over (\w+):\s*(.*)$")
PARTICIPANT = re.compile(r"^\s*(?:participant|actor)\s+(\w+)\s+as\s+(.*)$")


@dataclass
class Flowchart:
    labels: dict[str, str] = field(default_factory=dict)  # node id → label
    zones: dict[str, tuple[str, ...]] = field(default_factory=dict)  # node id → enclosing subgraph ids
    edges: list[tuple[str, str, str]] = field(default_factory=list)  # (source, target, label)
    classes: dict[str, set[str]] = field(default_factory=dict)  # class name → node ids
    subgraphs: list[str] = field(default_factory=list)


def flowchart(name: str, lang: str = "") -> Flowchart:
    chart, stack = Flowchart(), []
    for line in (DIAGRAMS / f"{name}{lang}.mmd").read_text().splitlines():
        if line.strip().startswith("%%"):
            continue
        if m := SUBGRAPH.match(line):
            stack.append(m.group(1))
            chart.subgraphs.append(m.group(1))
            continue
        if line.strip() == "end":
            stack.pop()
            continue
        if m := re.match(r"^\s*class\s+([\w,]+)\s+(\w+)", line):
            chart.classes.setdefault(m.group(2), set()).update(m.group(1).split(","))
            continue
        if m := NODE.match(line):
            chart.labels[m.group(1)] = m.group(2)
            chart.zones[m.group(1)] = tuple(stack)
        chart.edges += [(m.group(1), m.group(3), m.group(2) or "") for m in EDGE.finditer(line)]
    return chart


def sequence(name: str, lang: str = "") -> tuple[list[str], list[tuple[str, str, str]]]:
    """Participant ids in order, and the messages and notes in order (a note is (who, who, 'note: text'))."""
    participants, steps = [], []
    for line in (DIAGRAMS / f"{name}{lang}.mmd").read_text().splitlines():
        if m := PARTICIPANT.match(line):
            participants.append(m.group(1))
        elif m := MESSAGE.match(line):
            steps.append(m.groups())
        elif m := NOTE.match(line):
            steps.append((m.group(1), m.group(1), "note: " + m.group(2)))
    return participants, steps


def test_there_are_diagrams():
    expected = {"context", "containers", "data-flow", "request-flow", "agents", "rag", "memory"}
    assert expected <= set(NAMES)


@pytest.mark.parametrize("name", FLOWCHARTS)
def test_every_flowchart_has_a_portuguese_twin_with_the_same_nodes_zones_and_arrows(name):
    english, portuguese = flowchart(name), flowchart(name, ".pt-BR")
    assert english.labels.keys() == portuguese.labels.keys()
    assert english.zones == portuguese.zones
    assert [(s, t) for s, t, _ in english.edges] == [(s, t) for s, t, _ in portuguese.edges]
    assert english.classes == portuguese.classes
    assert english.labels != portuguese.labels  # it is translated, not copied


def test_the_sequence_has_a_portuguese_twin_with_the_same_steps():
    participants, steps = sequence("request-flow")
    participants_pt, steps_pt = sequence("request-flow", ".pt-BR")
    assert participants == participants_pt
    assert [(a, b) for a, b, _ in steps] == [(a, b) for a, b, _ in steps_pt]


def test_every_arrow_connects_declared_nodes():
    for name in FLOWCHARTS:
        chart = flowchart(name)
        for source, target, _ in chart.edges:
            assert {source, target} <= chart.labels.keys() | set(chart.subgraphs), (name, source, target)


def test_request_flow_pseudonymizes_before_the_model_and_guards_both_ends():
    _, steps = sequence("request-flow")
    index = {label: i for i, (_, _, label) in enumerate(steps)}

    def first(source: str, target: str) -> int:
        return next(i for i, (s, t, _) in enumerate(steps) if (s, t) == (source, target))

    token_check = next(i for label, i in index.items() if "verify the JWT" in label)
    guard_in = next(i for label, i in index.items() if label == "note: input guardrail")
    to_vault = first("O", "V")  # the CPF goes to the vault, encrypted, before the model sees anything
    to_model = first("O", "L")
    guard_out = next(i for label, i in index.items() if label.startswith("note: output guardrail"))
    # the final reply, not the one inside the "prompt attack" block
    answer = max(i for i, (s, t, _) in enumerate(steps) if (s, t) == ("O", "B"))
    assert token_check < guard_in < to_vault < to_model < guard_out < answer
    assert "#lt;CPF_1#gt;" in steps[to_model][2]


def test_the_llm_only_ever_talks_to_the_orchestrator():
    _, steps = sequence("request-flow")
    assert {t for s, t, _ in steps if s == "L"} == {"O"}
    assert {s for s, t, _ in steps if t == "L"} == {"O"}


def test_the_llm_is_untrusted_and_real_values_stay_in_the_trusted_zone():
    chart = flowchart("data-flow")
    assert chart.zones["llm"] == ("untrusted",)
    assert chart.zones["vault"] == ("trusted",)
    assert chart.zones["bff"] == ("trusted",)  # the supervisor's reveal
    trusted = {n for n, z in chart.zones.items() if "trusted" in z}
    untrusted = {n for n, z in chart.zones.items() if "untrusted" in z}
    for source, target, label in chart.edges:
        # real values never go straight from the trusted zone to the untrusted one
        assert not (source in trusted and target in untrusted), (source, target)
        if target == "llm":
            assert "#lt;CPF_1#gt;" in label  # the model only gets the pseudonym


def test_the_only_way_out_is_the_egress_proxy():
    chart = flowchart("containers")
    assert [n for n, z in chart.zones.items() if "egress" in z] == ["proxy"]
    for inside in ("orch", "gw", "vault", "mem", "kb"):
        assert chart.zones[inside] == ("private",), inside
    assert chart.zones["ollama"] == ("host",)
    assert chart.zones["openai"] == ()
    private = {n for n, z in chart.zones.items() if "private" in z}
    for source, target, _ in chart.edges:
        if source in private and target not in private:
            assert target == "proxy", (source, target)


def test_the_specialist_has_one_read_only_tool_and_writes_are_marked():
    chart = flowchart("agents")
    specialist = [n for n, z in chart.zones.items() if "specialist" in z]
    assert sorted(specialist) == ["kbagent", "search"]
    assert "read-only" in chart.labels["search"]
    assert "write" in chart.classes["sec"]  # the write scope is the security-relevant tool group
    assert ("agent", "kbagent", "") not in chart.edges  # delegation goes through the A2A tool


def test_aws_diagram_uses_the_official_groups_and_icons_on_both_pages():
    pages = ET.parse(AWS).getroot().findall("diagram")  # noqa: S314 (a file of this repository)
    assert len(pages) == 2

    def cells(page):
        return {c.get("id"): c for c in page.iter("mxCell")}

    english, portuguese = cells(pages[0]), cells(pages[1])
    assert english.keys() == portuguese.keys()
    for cid, cell in english.items():
        style = cell.get("style") or ""
        if cell.get("vertex") == "1" and cid not in {"managed"}:
            assert "mxgraph.aws4." in style, cid  # an official AWS shape, not a generic box
        assert portuguese[cid].get("parent") == cell.get("parent"), cid
    parent = {cid: c.get("parent") for cid, c in english.items()}
    assert parent["private"] == "vpc"
    assert parent["vpc"] == "region"
    assert parent["region"] == "cloud"
    for inside in ("bff", "orch", "kb", "valkey", "vpce"):
        assert parent[inside] == "private", inside
    for managed in ("gateway", "memory", "models", "guardrails", "kbase", "kms"):
        assert parent[managed] == "managed", managed


@pytest.mark.parametrize(
    ("svg", "text"),
    [
        ("aws-architecture.svg", "pseudonym vault"),
        ("aws-architecture-dark.svg", "pseudonym vault"),
        ("aws-architecture-pt-BR.svg", "cofre de pseudônimos"),
        ("aws-architecture-pt-BR-dark.svg", "cofre de pseudônimos"),
    ],
)
def test_aws_diagram_is_exported_in_both_languages_and_themes(svg, text):
    assert text in (ROOT / "docs" / "img" / svg).read_text()
