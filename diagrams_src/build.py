"""Render every architecture diagram: python -m diagrams_src.build <out_dir>."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from diagrams_src import aws_architecture, local_architecture, render_html, request_flow, trust_zones

DIAGRAMS: list[Callable[[Path], Path]] = [
    local_architecture.render,
    aws_architecture.render,
    request_flow.render,
    trust_zones.render,
]


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m diagrams_src.build <out_dir>", file=sys.stderr)
        return 2
    render_html.find_browser()
    out_dir = Path(argv[0]).resolve()
    for render in DIAGRAMS:
        print(render(out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
