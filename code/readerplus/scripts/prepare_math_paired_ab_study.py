from __future__ import annotations

import hashlib
import json
import random
import re
import sys
import unicodedata
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
from sympy import latex, srepr


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(SEMSTATE))

from scripts.prepare_math_answer_reader_v1 import numeric_answer, signature  # noqa: E402


RAW_TEST = SEMSTATE / "data" / "raw" / "hendrycks_math_test"
TRAIN = SEMSTATE / "data" / "normalized" / "math_answer_reader_v1.jsonl"
USED_TEST = (
    SEMSTATE / "data" / "normalized" / "math_test_strict_1000_numeric.jsonl"
)
USED_MATH500 = (
    SEMSTATE / "data" / "normalized" / "math500_five_head_numeric.jsonl"
)
USED_V1_DEV = ROOT / "data" / "paired_math_v1" / "DEV200.jsonl"
USED_V1_HOLDOUT = ROOT / "data" / "paired_math_v1" / "HOLDOUT500_SEALED.jsonl"
USED_V2_DEV = ROOT / "data" / "paired_math_v2" / "DEV200.jsonl"
USED_V2_HOLDOUT = ROOT / "data" / "paired_math_v2" / "HOLDOUT800_SEALED.jsonl"
OUT_DIR = ROOT / "data" / "paired_math_v1"
DEV = OUT_DIR / "DEV200.jsonl"
HOLDOUT = OUT_DIR / "HOLDOUT500_SEALED.jsonl"
MANIFEST = OUT_DIR / "SPLIT_MANIFEST.json"
SEED = "20261027-paired-math-abc-v1"
NEAR_THRESHOLD = 0.80
DEV_COUNT = 200
HOLDOUT_COUNT = 500


def digest(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def qkey(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()


def tokens(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"\\[a-zA-Z]+", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return set(re.sub(r"\s+", " ", text).strip().split())


def last_boxed(text: str) -> str | None:
    marker = r"\boxed{"
    result = None
    offset = 0
    while (start := text.find(marker, offset)) >= 0:
        cursor = start + len(marker)
        body_start = cursor
        depth = 1
        while cursor < len(text) and depth:
            if text[cursor] == "{":
                depth += 1
            elif text[cursor] == "}":
                depth -= 1
            cursor += 1
        if depth == 0:
            result = text[body_start : cursor - 1].strip()
        offset = cursor
    return result


def allocate(total: int, counts: dict[str, int]) -> dict[str, int]:
    raw = {
        subject: total * count / sum(counts.values())
        for subject, count in counts.items()
    }
    result = {subject: int(value) for subject, value in raw.items()}
    remaining = total - sum(result.values())
    for subject in sorted(
        raw,
        key=lambda subject: (raw[subject] - result[subject], counts[subject]),
        reverse=True,
    )[:remaining]:
        result[subject] += 1
    for subject in result:
        if result[subject] > counts[subject]:
            raise RuntimeError(f"allocation exceeds subject capacity: {subject}")
    return result


def hash_order(row: dict, salt: str) -> str:
    return hashlib.sha256(
        f"{SEED}:{salt}:{row['question']}".encode("utf-8")
    ).hexdigest()


def main() -> None:
    global OUT_DIR, DEV, HOLDOUT, MANIFEST, DEV_COUNT, HOLDOUT_COUNT, SEED
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    parser.add_argument("--dev-count", type=int, default=DEV_COUNT)
    parser.add_argument("--holdout-count", type=int, default=HOLDOUT_COUNT)
    parser.add_argument("--seed", default=SEED)
    args = parser.parse_args()
    OUT_DIR = Path(args.out_dir)
    DEV_COUNT = args.dev_count
    HOLDOUT_COUNT = args.holdout_count
    SEED = args.seed
    DEV = OUT_DIR / f"DEV{DEV_COUNT}.jsonl"
    HOLDOUT = OUT_DIR / f"HOLDOUT{HOLDOUT_COUNT}_SEALED.jsonl"
    MANIFEST = OUT_DIR / "SPLIT_MANIFEST.json"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    train = [
        json.loads(line)
        for line in TRAIN.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    used_questions = {
        qkey(row["question"])
        for path in (USED_TEST, USED_MATH500, USED_V1_DEV, USED_V1_HOLDOUT, USED_V2_DEV, USED_V2_HOLDOUT)
        for row in (
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    used_tokens = [
        tokens(row["question"])
        for path in (USED_TEST, USED_MATH500, USED_V1_DEV, USED_V1_HOLDOUT, USED_V2_DEV, USED_V2_HOLDOUT)
        for row in (
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    ]
    train_keys = {qkey(row["question"]) for row in train}
    train_tokens = [
        (row["id"], tokens(row["question"])) for row in train
    ]
    pools: dict[tuple, list] = defaultdict(list)
    for row in train:
        if row["split"] != "train":
            continue
        answer = numeric_answer(row["candidates"][row["gold_index"]])
        if answer is not None:
            pools[(row["subject"], signature(answer))].append(answer)
    pools = {
        key: list(dict.fromkeys(values))
        for key, values in pools.items()
    }

    con = duckdb.connect()
    candidates = []
    rejected = Counter()
    for parquet in sorted(RAW_TEST.rglob("*.parquet")):
        subject = parquet.parent.name
        source_rows = con.execute(
            f"select problem, solution from read_parquet('{parquet.as_posix()}')"
        ).fetchall()
        for source_index, (problem, solution) in enumerate(source_rows):
            key = qkey(problem)
            if key in used_questions or key in train_keys:
                rejected["used_or_train_exact"] += 1
                continue
            raw_answer = last_boxed(solution)
            answer = numeric_answer(raw_answer)
            if answer is None:
                rejected["not_numeric"] += 1
                continue
            pool = [
                value
                for value in pools.get((subject, signature(answer)), [])
                if value != answer
            ]
            if len(pool) < 3:
                rejected["insufficient_distractors"] += 1
                continue
            query_tokens = tokens(problem)
            best_id = None
            best = 0.0
            for reference_id, reference_tokens in train_tokens:
                if not query_tokens or not reference_tokens:
                    continue
                score = len(query_tokens & reference_tokens) / len(
                    query_tokens | reference_tokens
                )
                if score > best:
                    best = score
                    best_id = reference_id
            if best >= NEAR_THRESHOLD:
                rejected["near_duplicate_train_ge_080"] += 1
                continue
            used_best = 0.0
            for reference_tokens in used_tokens:
                if not query_tokens or not reference_tokens:
                    continue
                score = len(query_tokens & reference_tokens) / len(
                    query_tokens | reference_tokens
                )
                if score > used_best:
                    used_best = score
            if used_best >= NEAR_THRESHOLD:
                rejected["near_duplicate_used_test_ge_080"] += 1
                continue
            candidates.append(
                {
                    "id": f"paired_math_v2/{subject}/{source_index}.json",
                    "source_index": source_index,
                    "subject": subject,
                    "question": problem,
                    "boxed_answer": raw_answer,
                    "answer": answer,
                    "candidate_pool": pool,
                    "max_train_template_jaccard": round(best, 6),
                    "nearest_train_id": best_id,
                }
            )

    counts = Counter(row["subject"] for row in candidates)
    if sum(counts.values()) < DEV_COUNT + HOLDOUT_COUNT:
        raise RuntimeError("insufficient candidates")
    dev_alloc = allocate(DEV_COUNT, dict(counts))
    dev_rows = []
    for subject in sorted(counts):
        pool = [
            row for row in candidates if row["subject"] == subject
        ]
        pool.sort(key=lambda row: hash_order(row, "dev"))
        dev_rows.extend(pool[: dev_alloc[subject]])
    dev_ids = {row["id"] for row in dev_rows}
    remaining = [row for row in candidates if row["id"] not in dev_ids]
    holdout_counts = Counter(row["subject"] for row in remaining)
    holdout_alloc = allocate(HOLDOUT_COUNT, dict(holdout_counts))
    dev_tokens = [tokens(row["question"]) for row in dev_rows]
    holdout_rows = []
    for subject in sorted(holdout_counts):
        pool = [
            row
            for row in remaining
            if row["subject"] == subject
            and all(
                len(tokens(row["question"]) & ref)
                / max(1, len(tokens(row["question"]) | ref))
                < NEAR_THRESHOLD
                for ref in dev_tokens
            )
        ]
        pool.sort(key=lambda row: hash_order(row, "holdout"))
        holdout_rows.extend(pool[: holdout_alloc[subject]])

    if len(dev_rows) != DEV_COUNT or len(holdout_rows) != HOLDOUT_COUNT:
        raise RuntimeError(
            f"split mismatch: dev={len(dev_rows)}, holdout={len(holdout_rows)}"
        )
    if dev_ids & {row["id"] for row in holdout_rows}:
        raise RuntimeError("development/holdout overlap")

    def materialize(row: dict, split: str) -> dict:
        rng = random.Random(
            int(hash_order(row, split)[:16], 16)
        )
        values = [row["answer"], *rng.sample(row["candidate_pool"], 3)]
        rng.shuffle(values)
        if len(set(values)) != 4:
            raise RuntimeError("duplicate candidate values")
        gold_index = values.index(row["answer"])
        return {
            "id": row["id"],
            "split": split,
            "source": "EleutherAI/hendrycks_math test",
            "source_index": row["source_index"],
            "subject": row["subject"],
            "question": row["question"],
            "boxed_answer": row["boxed_answer"],
            "candidates": [latex(value) for value in values],
            "candidate_canonical": [srepr(value) for value in values],
            "gold_index": gold_index,
            "max_train_template_jaccard": row["max_train_template_jaccard"],
            "nearest_train_id": row["nearest_train_id"],
            "task": "same-question A/B/C paired math study",
        }

    dev_output = [materialize(row, "development") for row in dev_rows]
    holdout_output = [materialize(row, "fresh_holdout") for row in holdout_rows]
    DEV.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in dev_output),
        encoding="utf-8",
    )
    HOLDOUT.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False) + "\n"
            for row in holdout_output
        ),
        encoding="utf-8",
    )
    manifest = {
        "date": "2026-10-27",
        "seed": SEED,
        "source": str(RAW_TEST.relative_to(ROOT.parent)).replace("\\", "/"),
        "eligible_count": len(candidates),
        "eligible_by_subject": dict(sorted(counts.items())),
        "rejected": dict(rejected),
        "development": {
            "path": str(DEV.relative_to(ROOT)).replace("\\", "/"),
            "count": len(dev_output),
            "sha256": digest(DEV),
            "subject_counts": dict(
                sorted(Counter(row["subject"] for row in dev_output).items())
            ),
        },
        "fresh_holdout": {
            "path": str(HOLDOUT.relative_to(ROOT)).replace("\\", "/"),
            "count": len(holdout_output),
            "sha256": digest(HOLDOUT),
            "subject_counts": dict(
                sorted(Counter(row["subject"] for row in holdout_output).items())
            ),
        },
        "protocol": {
            "A": "question only; Native open answer",
            "B": "question + candidates; Native chooses",
            "C": "question + same candidates and same order; Reader chooses",
            "same_candidates_and_order_for_B_C": True,
        },
        "leakage_control": (
            "Exclude exact train overlap and all previously used MATH test/MATH-500 "
            "questions; exclude template Jaccard >= 0.80 against train and "
            "development/holdout cross-split near duplicates."
        ),
        "holdout_gold": (
            "gold_index and boxed_answer are in the sealed holdout file and must "
            "not be read until the protocol is frozen."
        ),
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {DEV}")
    print(f"wrote {HOLDOUT}")


if __name__ == "__main__":
    main()
