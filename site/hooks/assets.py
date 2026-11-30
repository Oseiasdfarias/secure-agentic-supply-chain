"""Copies the project's diagrams, brand marks and icons into the site at build time (one source in docs/)."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def on_pre_build(config, **kwargs):
    docs = Path(config["docs_dir"])
    shutil.copytree(ROOT / "docs/img", docs / "assets/img", dirs_exist_ok=True)
    shutil.copytree(ROOT / "docs/brand", docs / "assets/brand", dirs_exist_ok=True)
    icons = ROOT / "docs/diagrams/icons"
    shutil.copytree(icons, docs / "assets/icons", dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.md"))
