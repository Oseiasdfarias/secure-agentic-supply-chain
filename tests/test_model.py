import shutil
from pathlib import Path

import pytest

from diagrams_src import icons, model, render_html


def test_edge_to_unknown_node_is_rejected():
    d = model.Diagram("x", "t", "", children=(model.Node("a", "A", icon="x.png"),), edges=(model.Edge("a", "b"),))
    with pytest.raises(ValueError, match="unknown node 'b'"):
        d.validate()


def test_duplicate_ids_are_rejected():
    d = model.Diagram("x", "t", "", children=(model.Node("a", "A", icon="x.png"), model.Node("a", "B", icon="x.png")), edges=())
    with pytest.raises(ValueError, match="duplicate id 'a'"):
        d.validate()


def test_missing_brand_icon_falls_back_to_generic(tmp_path, monkeypatch):
    monkeypatch.setattr(icons, "BRAND_DIR", tmp_path)
    node = icons.brand("kc", "keycloak", "Keycloak")
    assert Path(node.icon).exists() and "generic" in node.icon


def test_agentcore_without_icon_uses_aws_bedrock(tmp_path, monkeypatch):
    monkeypatch.setattr(icons, "BRAND_DIR", tmp_path)
    node = icons.brand("orch", "agentcore", "orchestrator")
    assert node.icon.endswith("bedrock.png")


def test_unknown_brand_is_rejected():
    with pytest.raises(ValueError, match="unknown brand"):
        icons.brand("x", "nope", "x")


def test_check_browser_message(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.delenv("CHROME", raising=False)
    with pytest.raises(SystemExit, match="Chrome or Chromium not found"):
        render_html.find_browser()
