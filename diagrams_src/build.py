"""Render every architecture diagram: python -m diagrams_src.build <out_dir>."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from diagrams_src import aws_architecture, local_architecture, request_flow, trust_zones
from diagrams_src._common import check_graphviz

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
    check_graphviz()
    out_dir = Path(argv[0]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for render in DIAGRAMS:
        print(render(out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
