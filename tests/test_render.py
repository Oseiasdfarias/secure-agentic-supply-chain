"""scripts/render_diagrams.py: compact light and dark PNGs of the site's diagrams, for the README."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "render_diagrams.py"
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")


def browser_or_skip() -> None:
    """Rendering needs Chrome: skip locally if it is missing, but fail in CI where it must exist."""
    if os.environ.get("CHROME") or any(shutil.which(b) for b in BROWSERS):
        return
    if os.environ.get("CI") == "true":
        pytest.fail("Chrome/Chromium is required in CI to render the diagrams")
    pytest.skip("Chrome/Chromium not installed")


def test_render_requires_browser_in_ci(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.delenv("CHROME", raising=False)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception):
        browser_or_skip()
    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception):
        browser_or_skip()


def test_renders_light_and_dark_only_into_out_dir(tmp_path):
    browser_or_skip()
    work = tmp_path / "cwd"
    work.mkdir()
    subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "img"), "glance"],
        cwd=work, check=True, capture_output=True, timeout=300,
    )  # fmt: skip
    assert list(work.iterdir()) == []
    pngs = sorted(p.name for p in (tmp_path / "img").iterdir())
    assert pngs == ["glance-dark.png", "glance.png"]
    for png in pngs:
        data = (tmp_path / "img" / png).read_bytes()
        width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        assert width > 2 * height  # compact: much wider than tall
        assert len(data) > 30_000


def test_unknown_diagram_is_refused(tmp_path):
    run = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path), "nope"], check=False, capture_output=True, text=True
    )
    assert run.returncode == 1
    assert "unknown diagram(s): nope" in run.stderr
    assert not tmp_path.joinpath("nope.png").exists()


def test_missing_browser_gives_clear_message(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "CHROME"} | {"PATH": str(tmp_path)}
    run = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "img"), "glance"],
        check=False, env=env, capture_output=True, text=True,
    )  # fmt: skip
    assert run.returncode == 1
    assert "Chrome or Chromium not found" in run.stderr
