import shutil

import pytest
from diagrams import Diagram

from diagrams_src import _common


def test_missing_icon_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(_common, "ICONS", tmp_path)  # no icon files there
    with Diagram("t", filename=str(tmp_path / "t"), show=False, outformat="png"):
        node = _common.brand("keycloak", "keycloak")
    assert type(node).__name__ == "Rack"
    assert (tmp_path / "t.png").exists()


def test_present_icon_uses_custom(tmp_path, monkeypatch):
    src = next(_common.ICONS.glob("*.png"), None)
    if src is None:
        pytest.skip("no icons downloaded")
    monkeypatch.setattr(_common, "ICONS", src.parent)
    with Diagram("t", filename=str(tmp_path / "t"), show=False, outformat="png"):
        node = _common.brand(src.stem, src.stem)
    assert type(node).__name__ == "Custom"


def test_check_graphviz_message(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(SystemExit, match="Graphviz 'dot' not found"):
        _common.check_graphviz()


def test_agentcore_without_icon_uses_aws_bedrock(tmp_path, monkeypatch):
    monkeypatch.setattr(_common, "ICONS", tmp_path)
    with Diagram("t", filename=str(tmp_path / "t"), show=False, outformat="png"):
        node = _common.brand("agentcore", "orchestrator")
    assert type(node).__name__ == "Bedrock"


def test_step_is_a_box_with_label_inside(tmp_path):
    with Diagram("t", filename=str(tmp_path / "t"), show=False, outformat="png"):
        node = _common.step("2 input guardrail")
    attrs = node._attrs
    assert attrs["shape"] == "box" and attrs["labelloc"] == "c" and attrs["fixedsize"] == "false"
