"""Copy the Mermaid diagrams of site/diagrams/ into the README, between their markers.

The README shows the English diagrams as Mermaid blocks, which GitHub renders in the reader's theme. Each one
sits between ``<!-- diagram:<name> -->`` and ``<!-- /diagram -->``; this script rewrites what is between them
from ``site/diagrams/<name>.mmd``, so the README and the documentation site always show the same diagram.

usage: uv run python scripts/sync_diagrams.py [--check]
       --check exits with 1, and changes nothing, when the README is out of date
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
DIAGRAMS = ROOT / "site" / "diagrams"
BLOCK = re.compile(r"(<!-- diagram:([a-z0-9-]+) -->\n)(.*?)(<!-- /diagram -->)", re.DOTALL)


def synced(text: str, diagrams: Path = DIAGRAMS) -> str:
    """The README text with every marked block rebuilt from its Mermaid source."""

    def block(m: re.Match[str]) -> str:
        opening, name, _, closing = m.groups()
        source = (diagrams / f"{name}.mmd").read_text().strip()
        return f"{opening}\n```mermaid\n{source}\n```\n\n{closing}"

    return BLOCK.sub(block, text)


def main(argv: list[str]) -> int:
    current = README.read_text()
    expected = synced(current)
    if "--check" in argv:
        if current != expected:
            print("README.md diagrams are out of date: run make diagrams", file=sys.stderr)
            return 1
        return 0
    README.write_text(expected)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
