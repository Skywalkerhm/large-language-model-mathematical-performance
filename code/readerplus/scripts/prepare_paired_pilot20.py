from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import argparse


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "paired_math_v1"
SOURCE = DATA / "DEV200.jsonl"
OUTPUT = DATA / "PILOT20.jsonl"
MANIFEST = DATA / "PILOT20_MANIFEST.json"
SEED = "20261027-paired-pilot20"
ALLOCATION = {
    "algebra": 5,
    "counting_and_probability": 2,
    "geometry": 2,
    "intermediate_algebra": 3,
    "number_theory": 2,
    "prealgebra": 4,
    "precalculus": 2,
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    global SOURCE, OUTPUT, MANIFEST, SEED
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(SOURCE))
    parser.add_argument("--output", default=str(OUTPUT))
    parser.add_argument("--manifest", default=str(MANIFEST))
    parser.add_argument("--seed", default=SEED)
    args = parser.parse_args()
    SOURCE = Path(args.source)
    OUTPUT = Path(args.output)
    MANIFEST = Path(args.manifest)
    SEED = args.seed
    rows = read_jsonl(SOURCE)
    by_subject = defaultdict(list)
    for row in rows:
        by_subject[row["subject"]].append(row)
    selected = []
    for subject, count in ALLOCATION.items():
        pool = sorted(
            by_subject[subject],
            key=lambda row: hashlib.sha256(
                f"{SEED}:{row['id']}".encode("utf-8")
            ).hexdigest(),
        )
        if len(pool) < count:
            raise RuntimeError(f"not enough rows for {subject}")
        selected.extend(pool[:count])
    selected.sort(key=lambda row: row["id"])
    OUTPUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in selected),
        encoding="utf-8",
    )
    manifest = {
        "date": "2026-10-27",
        "source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "output": str(OUTPUT.relative_to(ROOT)).replace("\\", "/"),
        "seed": SEED,
        "count": len(selected),
        "subject_counts": dict(
            sorted(Counter(row["subject"] for row in selected).items())
        ),
        "sha256": hashlib.file_digest(
            OUTPUT.open("rb"), "sha256"
        ).hexdigest(),
        "role": "stratified protocol pilot; not a confirmatory holdout",
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
