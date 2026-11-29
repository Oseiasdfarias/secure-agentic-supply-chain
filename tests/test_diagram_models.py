import pytest
from diagram_models import MODELS, NAMES, items, load

ZONE_KINDS = {"vpc", "private", "sg", "public", "group", "untrusted", "semi", "trusted"}
NODE_KINDS = {"icon", "step", "control"}
EDGE_STYLES = {"danger", "warn", "dashed", "back"}


def test_the_four_diagrams_exist():
    assert NAMES == ["aws-architecture", "local-architecture", "request-flow", "trust-zones"]


@pytest.mark.parametrize("name", NAMES)
def test_model_is_consistent(name):
    model = load(name)
    all_items = items(model)
    ids = [it["id"] for it in all_items]
    assert len(ids) == len(set(ids)), "duplicate ids"
    nodes = {it["id"] for it in all_items if it["type"] == "node"}
    for e in model["edges"]:
        assert e["src"] in nodes, e
        assert e["dst"] in nodes, e
        assert set(e["style"].split()) <= EDGE_STYLES, e
    for it in all_items:
        if it["type"] == "zone":
            assert it["kind"] in ZONE_KINDS, it["id"]
        else:
            assert it["kind"] in NODE_KINDS, it["id"]
            if it["kind"] == "icon":
                assert (MODELS.parent / it["icon"]).exists(), f"{it['id']}: missing {it['icon']}"
