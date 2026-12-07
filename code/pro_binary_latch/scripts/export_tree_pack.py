"""Export the canonical Python tree into the installable generic JSON pack."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tree_spec import TREE  # noqa: E402


OUT = ROOT / "pbl" / "packs" / "generic.json"


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": 1,
        "name": "generic",
        "description": "Generic cross-domain task understanding tree.",
        "nodes": [asdict(node) for node in TREE],
    }
    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {OUT} ({len(TREE)} nodes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
