"""Render the site's HTML/CSS diagrams (site/diagrams/*.html) to compact PNGs for the README, light and dark.

usage: uv run --group docs python scripts/render_diagrams.py [out_dir] [name ...]
       (default out_dir: docs/img; default names: every English diagram)

One source for the site and the README: icons and logos are resolved by the site's own hook, and the
page uses the site's diagram stylesheet plus a compact layer (COMPACT): a wider, shorter canvas, tighter
spacing and the numbered steps in two columns, so a diagram reads at README width. Each diagram is
rendered twice with headless Chrome, first to measure it, then to screenshot it at that size:
<name>.png (light) and <name>-dark.png (dark).
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIAGRAMS = ROOT / "site" / "diagrams"
STYLES = ROOT / "site" / "docs" / "stylesheets" / "diagrams.css"
ICONS = ROOT / "docs" / "diagrams" / "icons"
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
THEMES = {"": "default", "-dark": "slate"}  # file suffix -> Material colour scheme
WIDTH = 1240  # CSS pixels: wider than the site's column, so rows sit side by side and the image is shorter
SCALE = 1.5
COMPACT = """
.dg { padding: 12px 12px 10px; }
.dg-title { margin-bottom: 8px; }
.dg-zone { padding: 16px 10px 8px; margin: 10px 0 2px; }
.dg-row { gap: 8px; flex-wrap: nowrap; }
.dg-row + .dg-row { margin-top: 8px; }
.dg-cols { gap: 10px; }
.dg-cols .dg-row { flex-wrap: wrap; }
.dg-cols .dg-node { min-width: 0; }
.dg-node { max-width: 330px; padding: 6px 9px; gap: 9px; border-radius: 12px; }
.dg-zone > .dg-node, .dg > .dg-node { max-width: 360px; }
.dg-zone > .dg-node + .dg-node { margin-top: 6px; }
.dg-ico { width: 38px; height: 38px; border-radius: 10px; }
.dg-ico img { width: 28px !important; height: 28px !important; }
.dg-ico .dg-svg { width: 22px; height: 22px; }
.dg-link { margin: 0; }
.dg-link::before { height: 6px; }
.dg-link::after { border-width: 6px; border-top-width: 8px; }
.dg-link.both::before { border-width: 6px; border-bottom-width: 8px; }
.dg-link span { padding: 1px 9px; margin: 1px 0; }
.dg-steps { grid-template-columns: 1fr 1fr; column-gap: 14px; row-gap: 8px; }
.dg-step { grid-template-columns: 34px 1fr; gap: 8px; padding-bottom: 0; }
.dg-step::before { width: 26px; height: 26px; margin-top: 12px; }
.dg-step::after { display: none; }
"""
PAGE_BG = {"default": "#ffffff", "slate": "#0d1117"}  # GitHub's light and dark backgrounds

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>{css}{compact}
html {{ font-size: 20px; }}
body {{ margin: 0; padding: 12px; width: {width}px; background: {bg};
  font-family: Inter, "Segoe UI", system-ui, sans-serif; -webkit-font-smoothing: antialiased; }}
:root {{ --md-code-font-family: "Geist Mono", "JetBrains Mono", ui-monospace, monospace; }}
.dg {{ margin: 0; }}
.dg-svg {{ width: 1.2em; height: 1.2em; fill: currentColor; }}
.dg-ico img {{ width: 1.3em; height: 1.3em; }}
</style></head>
<body data-md-color-scheme="{scheme}">{body}
<script>
addEventListener("load", () => {{
  const r = document.body.getBoundingClientRect();
  document.body.dataset.size = Math.ceil(r.width) + "x" + Math.ceil(r.height);
}});
</script></body></html>"""


def browser() -> str:
    found = os.environ.get("CHROME") or next(filter(None, map(shutil.which, BROWSERS)), None)
    if not found:
        sys.exit("Chrome or Chromium not found on PATH. Install one, or set CHROME=/path/to/chrome")
    return found


def _hook():  # the site's own token resolver ({{icon:…}}, {{logo:…}}, nested {{diagram:…}})
    path = ROOT / "site" / "hooks" / "diagrams.py"
    spec = importlib.util.spec_from_file_location("site_diagrams_hook", path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def names() -> list[str]:
    return sorted(p.stem for p in DIAGRAMS.glob("*.html") if "." not in p.stem)  # skip name.pt-BR.html


def render(out: Path, chosen: list[str]) -> list[Path]:
    chrome, hook = browser(), _hook()
    flags = ["--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             "--allow-file-access-from-files", "--virtual-time-budget=5000"]  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(ICONS, work / "assets" / "icons", ignore=shutil.ignore_patterns("*.md"))
        for name in chosen:
            body = hook._resolve((DIAGRAMS / f"{name}.html").read_text(), work.as_uri() + "/")
            for suffix, scheme in THEMES.items():
                page = work / f"{name}{suffix}.html"
                page.write_text(
                    PAGE.format(
                        css=STYLES.read_text(),
                        compact=COMPACT,
                        width=WIDTH,
                        bg=PAGE_BG[scheme],
                        scheme=scheme,
                        body=body,
                    )
                )
                dom = subprocess.run(
                    [chrome, *flags, "--window-size=1200,4000", "--dump-dom", page.as_uri()],
                    capture_output=True, text=True, check=True, timeout=120,
                ).stdout  # fmt: skip
                size = re.search(r'data-size="(\d+)x(\d+)"', dom)
                if not size:
                    sys.exit(f"layout did not finish for {name}")
                target = out / f"{name}{suffix}.png"
                subprocess.run(
                    [chrome, *flags, f"--force-device-scale-factor={SCALE}",
                     f"--window-size={size[1]},{size[2]}", f"--screenshot={target}", page.as_uri()],
                    capture_output=True, check=True, timeout=120, cwd=work,
                )  # fmt: skip
                written.append(target)
                print(target)
    return written


def main(argv: list[str]) -> None:
    out = Path(argv[0]).resolve() if argv else ROOT / "docs" / "img"
    chosen = argv[1:] or names()
    unknown = sorted(set(chosen) - set(names()))
    if unknown:
        sys.exit(f"unknown diagram(s): {', '.join(unknown)}")
    render(out, chosen)


if __name__ == "__main__":
    main(sys.argv[1:])
