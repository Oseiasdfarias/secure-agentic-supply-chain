import os
import shutil
import subprocess

import pytest
from diagram_models import NAMES, ROOT

SCRIPT = ROOT / "scripts" / "render-diagrams.sh"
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


def test_renders_every_diagram_only_into_out_dir(tmp_path):
    browser_or_skip()
    work = tmp_path / "cwd"
    work.mkdir()
    subprocess.run(
        [str(SCRIPT), str(tmp_path / "img")], cwd=work, check=True, capture_output=True, timeout=300
    )
    assert list(work.iterdir()) == []
    pngs = sorted((tmp_path / "img").iterdir())
    assert [p.stem for p in pngs] == NAMES
    assert all(p.stat().st_size > 50_000 for p in pngs)


def test_missing_browser_gives_clear_message(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "dirname", "realpath", "basename", "mkdir", "grep"):
        target = subprocess.run(
            ["bash", "-c", f"command -v {tool}"], check=False, capture_output=True, text=True
        ).stdout.strip()
        (bin_dir / tool).symlink_to(target)
    env = {k: v for k, v in os.environ.items() if k != "CHROME"} | {"PATH": str(bin_dir)}
    run = subprocess.run(
        [str(SCRIPT), str(tmp_path / "img")], check=False, env=env, capture_output=True, text=True
    )
    assert run.returncode == 1
    assert "Chrome or Chromium not found" in run.stderr
