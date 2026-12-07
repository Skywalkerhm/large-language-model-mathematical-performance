from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "independent" / "olympiadbench"
SOURCE = DATA / "OLYMPIADBENCH_TEXT_MATH_EN_670_STRICT_CLEAN.jsonl"
OUTPUT = DATA / "ACTIVE_100_NUMERIC.jsonl"
MANIFEST = DATA / "ACTIVE_100_NUMERIC_MANIFEST.json"
SEED = "20261024-active-open"
TARGET_COUNT = 100


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def allocate(total: int, counts: dict[str, int]) -> dict[str, int]:
    raw = {subject: total * count / sum(counts.values()) for subject, count in counts.items()}
    allocated = {subject: int(value) for subject, value in raw.items()}
    remainder = total - sum(allocated.values())
    order = sorted(
        raw,
        key=lambda subject: (raw[subject] - allocated[subject], counts[subject]),
        reverse=True,
    )
    for subject in order[:remainder]:
        allocated[subject] += 1
    return allocated


def main() -> None:
    rows = [
        json.loads(line)
        for line in SOURCE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    eligible = [
        row
        for row in rows
        if not row["is_multiple_answer"] and row["answer_type"] == "Numerical"
    ]
    counts = Counter(row["subject"] for row in eligible)
    allocation = allocate(TARGET_COUNT, dict(counts))
    by_subject = defaultdict(list)
    for row in eligible:
        by_subject[row["subject"]].append(row)

    selected = []
    for subject in sorted(by_subject):
        pool = sorted(
            by_subject[subject],
            key=lambda row: hashlib.sha256(
                f"{SEED}:{row['id']}".encode("utf-8")
            ).hexdigest(),
        )
        selected.extend(pool[: allocation[subject]])
    selected.sort(key=lambda row: row["id"])

    if len(selected) != TARGET_COUNT:
        raise RuntimeError(f"selected {len(selected)} != {TARGET_COUNT}")
    if len({row["id"] for row in selected}) != TARGET_COUNT:
        raise RuntimeError("duplicate selected IDs")

    OUTPUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in selected),
        encoding="utf-8",
    )
    manifest = {
        "date": "2026-10-24",
        "role": "frozen active-solve evaluation set; do not tune prompts on these answers",
        "source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "output": str(OUTPUT.relative_to(ROOT)).replace("\\", "/"),
        "seed": SEED,
        "source_count": len(rows),
        "eligible_single_numeric_count": len(eligible),
        "eligible_by_subject": dict(sorted(counts.items())),
        "selected_by_subject": dict(
            sorted(Counter(row["subject"] for row in selected).items())
        ),
        "selected_allocation": allocation,
        "count": len(selected),
        "output_sha256": sha256(OUTPUT),
        "selection": (
            "Stratified by subject; deterministic SHA-256 ordering within subject; "
            "only strict-clean single-answer Numerical questions."
        ),
        "gold_usage": (
            "Gold answers are used only for later grading and are never included "
            "in model prompts or candidate-generation logic."
        ),
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {OUTPUT}")
    print(f"wrote {MANIFEST}")


if __name__ == "__main__":
    main()
