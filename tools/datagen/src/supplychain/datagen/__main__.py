"""usage: python -m supplychain.datagen <out_dir>"""

from __future__ import annotations

import sys
from pathlib import Path

from supplychain.datagen.tables import generate
from supplychain.datagen.writer import write


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m supplychain.datagen <out_dir>", file=sys.stderr)
        return 2
    for path in write(generate(), Path(argv[0])):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
