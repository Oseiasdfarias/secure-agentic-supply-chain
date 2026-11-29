import os
import subprocess
from pathlib import Path

import pytest

from diagram_models import NAMES, ROOT

SCRIPT = ROOT / "scripts" / "render-diagrams.sh"


def test_renders_every_diagram_only_into_out_dir(tmp_path):
    work = tmp_path / "cwd"
    work.mkdir()
    subprocess.run([str(SCRIPT), str(tmp_path / "img")], cwd=work, check=True, capture_output=True, timeout=300)
    assert list(work.iterdir()) == []
    pngs = sorted((tmp_path / "img").iterdir())
    assert [p.stem for p in pngs] == NAMES
    assert all(p.stat().st_size > 50_000 for p in pngs)


def test_missing_browser_gives_clear_message(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "dirname", "realpath", "basename", "mkdir", "grep"):
        target = subprocess.run(["bash", "-c", f"command -v {tool}"], capture_output=True, text=True).stdout.strip()
        (bin_dir / tool).symlink_to(target)
    env = {k: v for k, v in os.environ.items() if k != "CHROME"} | {"PATH": str(bin_dir)}
    run = subprocess.run([str(SCRIPT), str(tmp_path / "img")], env=env, capture_output=True, text=True)
    assert run.returncode == 1
    assert "Chrome or Chromium not found" in run.stderr
