"""Portable helper used by the pro-binary-latch skill."""
from __future__ import annotations

import sys
from pathlib import Path


try:
    from pbl.cli import main as pbl_main
except ImportError:
    PROJECT = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(PROJECT))
    from pbl.cli import main as pbl_main


def main() -> int:
    args = ["parse", *sys.argv[1:]]
    return pbl_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
