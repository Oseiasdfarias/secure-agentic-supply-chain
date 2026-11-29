"""Render a Diagram to PNG: HTML/CSS template + ELK.js layout, screenshotted by headless Chrome."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from diagrams_src.model import Diagram

WEB = Path(__file__).parent / "web"
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
FLAGS = ["--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
         "--allow-file-access-from-files", "--virtual-time-budget=20000"]
SCALE = "1.5"


def find_browser() -> str:
    """Path to Chrome/Chromium (override with $CHROME), or a clear error."""
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in BROWSERS:
        if path := shutil.which(name):
            return path
    raise SystemExit("Chrome or Chromium not found on PATH. Install one, or set CHROME=/path/to/chrome")


def _page(diagram: Diagram, build: Path) -> Path:
    data = diagram.validate().to_json()
    icons_dir = build / "icons"
    icons_dir.mkdir()
    copied: dict[str, str] = {}

    def fix(items: list[dict]) -> None:
        for it in items:
            if it["type"] == "zone":
                fix(it["children"])
            elif it["icon"]:
                src = it["icon"]
                if src not in copied:
                    copied[src] = f"icons/{len(copied)}-{Path(src).name}"
                    shutil.copy(src, build / copied[src])
                it["icon"] = copied[src]

    fix(data["children"])
    shutil.copy(WEB / "elk.bundled.js", build / "elk.bundled.js")
    html = (WEB / "template.html").read_text().replace("/*MODEL*/null", json.dumps(data, ensure_ascii=False))
    page = build / "index.html"
    page.write_text(html)
    return page


def render(diagram: Diagram, out_dir: Path) -> Path:
    """Write out_dir/<name>.png and return its path."""
    browser = find_browser()
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir.resolve() / f"{diagram.name}.png"
    with tempfile.TemporaryDirectory() as tmp:
        page = _page(diagram, Path(tmp))
        url = page.as_uri()
        dom = subprocess.run([browser, *FLAGS, "--window-size=6000,4000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=120, cwd=tmp).stdout
        m = re.search(r'data-size="(\d+)x(\d+)"', dom)
        if not m:
            raise RuntimeError(f"layout did not finish for {diagram.name}")
        w, h = m.groups()
        subprocess.run([browser, *FLAGS, f"--force-device-scale-factor={SCALE}", f"--window-size={w},{h}",
                        f"--screenshot={out}", url], capture_output=True, timeout=120, cwd=tmp, check=True)
    if not out.exists():
        raise RuntimeError(f"screenshot failed for {diagram.name}")
    return out
