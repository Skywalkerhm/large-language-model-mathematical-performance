from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "independent" / "olympiadbench"
SOURCE = DATA / "OLYMPIADBENCH_TEXT_MATH_EN_670_STRICT_CLEAN.jsonl"
USED = DATA / "ACTIVE_100_NUMERIC.jsonl"
OUT_DIR = DATA / "study_v1"
DEV = OUT_DIR / "DEV40.jsonl"
HOLDOUT_QUESTIONS = OUT_DIR / "HOLDOUT100_QUESTIONS.jsonl"
HOLDOUT_GOLD = OUT_DIR / "HOLDOUT100_GOLD_SEALED.jsonl"
MANIFEST = OUT_DIR / "SPLIT_MANIFEST.json"
SEED = "20261027-readerplus-study-v1"


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def allocate(total: int, counts: dict[str, int]) -> dict[str, int]:
    raw = {
        subject: total * count / sum(counts.values())
        for subject, count in counts.items()
    }
    result = {subject: int(value) for subject, value in raw.items()}
    remaining = total - sum(result.values())
    ranking = sorted(
        raw,
        key=lambda subject: (raw[subject] - result[subject], counts[subject]),
        reverse=True,
    )
    for subject in ranking[:remaining]:
        result[subject] += 1
    return result


def pick(pool: list[dict], allocation: dict[str, int], salt: str) -> list[dict]:
    by_subject = defaultdict(list)
    for row in pool:
        by_subject[row["subject"]].append(row)
    selected = []
    for subject in sorted(by_subject):
        ordered = sorted(
            by_subject[subject],
            key=lambda row: hashlib.sha256(
                f"{SEED}:{salt}:{row['id']}".encode("utf-8")
            ).hexdigest(),
        )
        selected.extend(ordered[: allocation[subject]])
    selected.sort(key=lambda row: row["id"])
    return selected


def public_question(row: dict) -> dict:
    return {
        "id": row["id"],
        "source_id": row["source_id"],
        "source": row["source"],
        "split": "development" if row["id"] in DEV_IDS else "fresh_holdout",
        "subject": row["subject"],
        "question": row["question"],
        "answer_type": row["answer_type"],
        "is_multiple_answer": row["is_multiple_answer"],
        "unit": row["unit"],
        "language": row["language"],
        "modality": row["modality"],
    }


def sealed_gold(row: dict) -> dict:
    return {
        "id": row["id"],
        "final_answers": row["final_answers"],
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_rows = read_jsonl(SOURCE)
    used_ids = {row["id"] for row in read_jsonl(USED)}
    remaining = [row for row in all_rows if row["id"] not in used_ids]
    eligible = [
        row
        for row in remaining
        if not row["is_multiple_answer"] and row["answer_type"] == "Numerical"
    ]
    if len(eligible) != 404:
        raise RuntimeError(f"expected 404 eligible rows, got {len(eligible)}")

    counts = Counter(row["subject"] for row in eligible)
    dev_allocation = allocate(40, dict(counts))
    dev_rows = pick(eligible, dev_allocation, "dev")
    dev_ids = {row["id"] for row in dev_rows}

    remaining_after_dev = [row for row in eligible if row["id"] not in dev_ids]
    holdout_counts = Counter(row["subject"] for row in remaining_after_dev)
    holdout_allocation = allocate(100, dict(holdout_counts))
    holdout_rows = pick(
        remaining_after_dev, holdout_allocation, "fresh-holdout"
    )

    global DEV_IDS
    DEV_IDS = dev_ids
    DEV.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in dev_rows),
        encoding="utf-8",
    )
    HOLDOUT_QUESTIONS.write_text(
        "".join(
            json.dumps(public_question(row), ensure_ascii=False) + "\n"
            for row in holdout_rows
        ),
        encoding="utf-8",
    )
    HOLDOUT_GOLD.write_text(
        "".join(
            json.dumps(sealed_gold(row), ensure_ascii=False) + "\n"
            for row in holdout_rows
        ),
        encoding="utf-8",
    )

    if len(dev_rows) != 40 or len(holdout_rows) != 100:
        raise RuntimeError("split count mismatch")
    if dev_ids & {row["id"] for row in holdout_rows}:
        raise RuntimeError("development/holdout overlap")
    if dev_ids & used_ids or {row["id"] for row in holdout_rows} & used_ids:
        raise RuntimeError("used diagnostic overlap")

    manifest = {
        "date": "2026-10-27",
        "seed": SEED,
        "source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "used_diagnostic": str(USED.relative_to(ROOT)).replace("\\", "/"),
        "remaining_eligible_count": len(eligible),
        "remaining_subjects": dict(sorted(counts.items())),
        "development": {
            "path": str(DEV.relative_to(ROOT)).replace("\\", "/"),
            "count": len(dev_rows),
            "sha256": sha256(DEV),
            "subject_counts": dict(
                sorted(Counter(row["subject"] for row in dev_rows).items())
            ),
        },
        "fresh_holdout": {
            "questions_path": str(HOLDOUT_QUESTIONS.relative_to(ROOT)).replace(
                "\\", "/"
            ),
            "questions_sha256": sha256(HOLDOUT_QUESTIONS),
            "gold_sealed_path": str(HOLDOUT_GOLD.relative_to(ROOT)).replace(
                "\\", "/"
            ),
            "gold_sealed_sha256": sha256(HOLDOUT_GOLD),
            "count": len(holdout_rows),
            "subject_counts": dict(
                sorted(Counter(row["subject"] for row in holdout_rows).items())
            ),
        },
        "isolation": {
            "development_uses_gold_for_development_only": True,
            "fresh_holdout_questions_exclude_gold": True,
            "fresh_holdout_gold_must_not_be_read_before_protocol_freeze": True,
            "used_100_diagnostic_excluded": True,
        },
        "selection": (
            "Stratified by subject; deterministic SHA-256 order within subject; "
            "single-answer Numerical only."
        ),
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {DEV}")
    print(f"wrote {HOLDOUT_QUESTIONS}")
    print(f"wrote {HOLDOUT_GOLD}")


if __name__ == "__main__":
    main()
