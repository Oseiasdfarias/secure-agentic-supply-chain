"""The diagrams must tell the same security story as the design (trust boundaries, data paths)."""

import re
from pathlib import Path

from diagrams_src import local_architecture, request_flow, trust_zones


def edges(render, tmp_path: Path) -> set[tuple[str, str, str]]:
    """(source label, target label, edge label) for every edge, read from the Graphviz output."""
    dot = render(tmp_path, fmt="dot").read_text().replace("\\\n", "")
    labels = {}
    for node_id, attrs in re.findall(r'^\s*"?(\w+)"?\s*\[(.*?)\];', dot, re.S | re.M):
        m = re.search(r'\blabel=(?:"([^"]*)"|(\w+))', attrs)
        if m:
            labels[node_id] = (m[1] or m[2]).replace("\\n", " ")
    out = set()
    for src, dst, attrs in re.findall(r'"?(\w+)"?\s*->\s*"?(\w+)"?\s*\[(.*?)\];', dot, re.S):
        lab = re.search(r"xlabel=<(.*)>", attrs, re.S)
        text = re.sub(r"<[^>]+>", " ", lab[1]) if lab else ""
        text = text.replace("&lt;", "<").replace("&gt;", ">")
        out.add((labels.get(src, src), labels.get(dst, dst), " ".join(text.split())))
    return out


def has_edge(es, src: str, dst: str, label: str = "") -> bool:
    return any(src in s and dst in d and label in lab for s, d, lab in es)


def test_llm_never_calls_tools_or_specialist_directly(tmp_path):
    es = edges(request_flow.render, tmp_path)
    assert not has_edge(es, "LLM", "tools-gateway")
    assert not has_edge(es, "LLM", "kb-specialist")
    assert has_edge(es, "dispatch", "tools-gateway")
    assert has_edge(es, "dispatch", "kb-specialist")


def test_tool_results_return_through_pii_layer(tmp_path):
    es = edges(request_flow.render, tmp_path)
    assert has_edge(es, "tools-gateway", "PII", "re-pseudonymized")
    assert has_edge(es, "kb-specialist", "PII", "re-pseudonymized")


def test_orchestrator_writes_pseudonyms_to_vault(tmp_path):
    assert has_edge(edges(trust_zones.render, tmp_path), "orchestrator", "vault", "write-only")
    assert has_edge(edges(local_architecture.render, tmp_path / "l"), "orchestrator", "vault", "write-only")


def test_raw_input_is_marked_as_real_pii(tmp_path):
    assert has_edge(edges(trust_zones.render, tmp_path), "user input", "orchestrator", "real PII")
