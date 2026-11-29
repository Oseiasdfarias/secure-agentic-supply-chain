"""The diagrams must tell the same security story as the design (trust boundaries, data paths)."""

from diagram_models import labelled_edges, load


def edges(name: str) -> set[tuple[str, str, str]]:
    return labelled_edges(load(name))


def has_edge(es, src: str, dst: str, label: str = "") -> bool:
    return any(src in s and dst in d and label in lab for s, d, lab in es)


def test_llm_never_calls_tools_or_specialist_directly(tmp_path):
    es = edges("request-flow")
    assert not has_edge(es, "LLM", "tools-gateway")
    assert not has_edge(es, "LLM", "kb-specialist")
    assert has_edge(es, "dispatch", "tools-gateway")
    assert has_edge(es, "dispatch", "kb-specialist")


def test_tool_results_return_through_pii_layer(tmp_path):
    es = edges("request-flow")
    assert has_edge(es, "tools-gateway", "PII", "re-pseudonymized")
    assert has_edge(es, "kb-specialist", "PII", "re-pseudonymized")


def test_orchestrator_writes_pseudonyms_to_vault(tmp_path):
    assert has_edge(edges("trust-zones"), "orchestrator", "vault", "write-only")
    assert has_edge(edges("local-architecture"), "orchestrator", "vault", "write-only")


def test_raw_input_is_marked_as_real_pii(tmp_path):
    assert has_edge(edges("trust-zones"), "user input", "orchestrator", "real PII")
