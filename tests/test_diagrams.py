import pytest

from diagrams_src import build

EXPECTED = ["aws-architecture.png", "local-architecture.png", "request-flow.png", "trust-zones.png"]


@pytest.mark.parametrize("fn", build.DIAGRAMS, ids=lambda f: f.__module__)
def test_each_diagram_renders(fn, tmp_path):
    out = fn(tmp_path)
    assert out.parent == tmp_path and out.suffix == ".png"
    assert out.stat().st_size > 10_000


def test_render_writes_only_to_out_dir(tmp_path, monkeypatch):  # noqa: D103
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)
    assert build.main([str(tmp_path / "img")]) == 0
    assert list(work.iterdir()) == []
    assert sorted(p.name for p in (tmp_path / "img").iterdir()) == EXPECTED


def test_rerender_is_idempotent(tmp_path):
    assert build.main([str(tmp_path)]) == 0
    assert build.main([str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == EXPECTED
