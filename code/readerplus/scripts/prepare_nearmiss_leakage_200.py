from __future__ import annotations

import hashlib
import json
from pathlib import Path

import prepare_rq3_leakage_50 as p50


ROOT = Path(__file__).resolve().parents[1]
DEV200 = ROOT / "data" / "paired_math_v2" / "DEV200.jsonl"
OUT_DIR = ROOT / "data" / "paired_math_v2" / "rq3_leakage"


def digest(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def main() -> None:
    rows = p50.read_jsonl(DEV200)
    nearmiss = [p50.materialize_near_wrong(row) for row in rows]
    leakage = [p50.materialize_leakage(row) for row in rows]

    nearmiss_path = OUT_DIR / "DEV200_nearmiss.jsonl"
    leakage_path = OUT_DIR / "DEV200_leakage.jsonl"
    nearmiss_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in nearmiss),
        encoding="utf-8",
    )
    leakage_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in leakage),
        encoding="utf-8",
    )
    manifest = {
        "date": "2026-10-28",
        "count": len(rows),
        "nearmiss_path": str(nearmiss_path.relative_to(ROOT)).replace("\\", "/"),
        "nearmiss_sha256": digest(nearmiss_path),
        "leakage_path": str(leakage_path.relative_to(ROOT)).replace("\\", "/"),
        "leakage_sha256": digest(leakage_path),
    }
    manifest_path = OUT_DIR / "DEV200_RQ3_MANIFEST.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {nearmiss_path}")
    print(f"wrote {leakage_path}")


if __name__ == "__main__":
    main()
