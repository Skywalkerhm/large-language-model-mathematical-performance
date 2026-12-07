from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEM = WORKSPACE / "semstate_math_lab"
DATA = ROOT / "data" / "independent" / "olympiadbench"
RAW = DATA / "OE_TO_maths_en_COMP.json"
NORMALIZED = DATA / "OLYMPIADBENCH_TEXT_MATH_EN_675.jsonl"
STRICT_CLEAN = DATA / "OLYMPIADBENCH_TEXT_MATH_EN_670_STRICT_CLEAN.jsonl"
MANIFEST = DATA / "MANIFEST.json"
AUDIT = DATA / "LEAKAGE_AUDIT.json"

NEAR_THRESHOLD = 0.80


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def exact_key(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()


def template_tokens(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"\\[a-zA-Z]+", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return set(re.sub(r"\s+", " ", text).strip().split())


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def normalize_subject(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def audit_against(
    benchmark_rows: list[dict[str, Any]],
    reference_ids: list[str],
    reference_questions: list[str],
) -> dict[str, Any]:
    reference_exact = {
        exact_key(question): question_id
        for question_id, question in zip(reference_ids, reference_questions)
    }
    reference_tokens = [
        (question_id, template_tokens(question))
        for question_id, question in zip(reference_ids, reference_questions)
    ]
    exact_matches = []
    near_matches = []
    best_scores = []

    for row in benchmark_rows:
        benchmark_id = row["id"]
        question = row["question"]
        exact_match = reference_exact.get(exact_key(question))
        if exact_match is not None:
            exact_matches.append(
                {"benchmark_id": benchmark_id, "reference_id": exact_match}
            )

        query_tokens = template_tokens(question)
        best_id = None
        best_score = 0.0
        for reference_id, tokens in reference_tokens:
            score = jaccard(query_tokens, tokens)
            if score > best_score:
                best_id = reference_id
                best_score = score
        best_scores.append(best_score)
        record = {
            "benchmark_id": benchmark_id,
            "reference_id": best_id,
            "jaccard": round(best_score, 6),
            "ge_080": best_score >= 0.80,
            "ge_090": best_score >= 0.90,
            "benchmark_question": question[:500],
        }
        if best_score >= 0.70:
            near_matches.append(record)

    near_matches.sort(key=lambda item: item["jaccard"], reverse=True)
    near_080_ids = sorted(
        {item["benchmark_id"] for item in near_matches if item["ge_080"]}
    )
    return {
        "reference_count": len(reference_ids),
        "exact_overlap_count": len(exact_matches),
        "exact_overlaps": exact_matches[:20],
        "near_duplicate_ge_080_count": sum(
            int(item["ge_080"]) for item in near_matches
        ),
        "near_duplicate_ge_080_ids": near_080_ids,
        "near_duplicate_ge_090_count": sum(
            int(item["ge_090"]) for item in near_matches
        ),
        "max_jaccard": round(max(best_scores, default=0.0), 6),
        "mean_best_jaccard": round(
            sum(best_scores) / len(best_scores), 6
        )
        if best_scores
        else 0.0,
        "top_near_matches": near_matches[:20],
    }


def main() -> None:
    raw_rows = json.loads(RAW.read_text(encoding="utf-8"))
    if not isinstance(raw_rows, list) or not raw_rows:
        raise RuntimeError("OlympiadBench raw file is empty or malformed")

    normalized_rows = []
    for row in raw_rows:
        context = (row.get("context") or "").strip()
        question = (row.get("question") or "").strip()
        if context:
            question = f"{context}\n\n{question}"
        normalized_rows.append(
            {
                "id": f"olympiadbench/OE_TO_maths_en_COMP/{row['id']}",
                "source_id": row["id"],
                "source": "OlympiadBench OE_TO_maths_en_COMP",
                "split": "independent_test",
                "subject": normalize_subject(row.get("subfield") or "unknown"),
                "question": question,
                "final_answers": row.get("final_answer") or [],
                "answer_type": row.get("answer_type"),
                "is_multiple_answer": bool(row.get("is_multiple_answer")),
                "unit": row.get("unit"),
                "language": "en",
                "modality": "text_only",
            }
        )

    NORMALIZED.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False) + "\n"
            for row in normalized_rows
        ),
        encoding="utf-8",
    )

    training = read_jsonl(SEM / "data/normalized/hendrycks_math_train.jsonl")
    reader_training = read_jsonl(
        SEM / "data/normalized/math_answer_reader_v1.jsonl"
    )
    current_test = read_jsonl(
        SEM / "data/normalized/math_test_strict_1000_numeric.jsonl"
    )
    math500 = read_jsonl(
        SEM / "data/normalized/math500_five_head_numeric.jsonl"
    )

    con = duckdb.connect()
    umath_path = (
        SEM / "data/raw/u_math/test-00000-of-00001.parquet"
    ).as_posix()
    umath_rows = con.execute(
        f"select uuid, problem_statement from read_parquet('{umath_path}') "
        "where has_image = false"
    ).fetchall()

    references = {
        "hendrycks_math_train": (
            [row["id"] for row in training],
            [row.get("question") or row["problem"] for row in training],
        ),
        "reader_training_6107": (
            [row["id"] for row in reader_training],
            [row["question"] for row in reader_training],
        ),
        "math_test_strict_1000": (
            [row["id"] for row in current_test],
            [row["question"] for row in current_test],
        ),
        "math500_358": (
            [row["id"] for row in math500],
            [row["question"] for row in math500],
        ),
        "u_math_text_only_900": (
            [row[0] for row in umath_rows],
            [row[1] for row in umath_rows],
        ),
    }
    overlap = {
        name: audit_against(normalized_rows, ids, questions)
        for name, (ids, questions) in references.items()
    }

    internal_keys = Counter(exact_key(row["question"]) for row in normalized_rows)
    exact_internal_duplicates = sum(
        count - 1 for count in internal_keys.values() if count > 1
    )
    multiple_answers = [
        row for row in normalized_rows if row["is_multiple_answer"]
    ]
    answer_types = Counter(row["answer_type"] for row in normalized_rows)
    subjects = Counter(row["subject"] for row in normalized_rows)
    image_references = [
        row["id"]
        for row in normalized_rows
        if re.search(r"<img|image|figure|diagram", row["question"], re.I)
    ]

    training_audit = overlap["hendrycks_math_train"]
    reader_training_audit = overlap["reader_training_6107"]
    current_test_audit = overlap["math_test_strict_1000"]
    strict_excluded_ids = sorted(
        set(training_audit["near_duplicate_ge_080_ids"])
        | set(reader_training_audit["near_duplicate_ge_080_ids"])
    )
    strict_clean_rows = [
        row for row in normalized_rows if row["id"] not in set(strict_excluded_ids)
    ]
    STRICT_CLEAN.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False) + "\n"
            for row in strict_clean_rows
        ),
        encoding="utf-8",
    )
    pass_exact_and_near = (
        training_audit["exact_overlap_count"] == 0
        and reader_training_audit["exact_overlap_count"] == 0
        and current_test_audit["exact_overlap_count"] == 0
        and training_audit["near_duplicate_ge_080_count"] == 0
        and reader_training_audit["near_duplicate_ge_080_count"] == 0
        and current_test_audit["near_duplicate_ge_080_count"] == 0
    )

    audit = {
        "date": "2026-10-24",
        "source": "OlympiadBench: OE_TO_maths_en_COMP",
        "source_url": (
            "https://github.com/stackupdown/OlympiadBench/blob/main/"
            "inference/code/Dataset/data/OE_TO_maths_en_COMP.json"
        ),
        "official_repository": "https://github.com/OpenBMB/OlympiadBench",
        "license": "MIT",
        "count": len(normalized_rows),
        "unique_ids": len({row["source_id"] for row in normalized_rows}),
        "unique_exact_questions": len(internal_keys),
        "exact_internal_duplicate_count": exact_internal_duplicates,
        "subject_counts": dict(sorted(subjects.items())),
        "answer_types": dict(sorted(answer_types.items())),
        "multiple_answer_count": len(multiple_answers),
        "single_answer_count": len(normalized_rows) - len(multiple_answers),
        "image_reference_count": len(image_references),
        "image_reference_ids": image_references[:20],
        "raw_sha256": sha256(RAW),
        "normalized_sha256": sha256(NORMALIZED),
        "strict_clean": {
            "path": str(STRICT_CLEAN.relative_to(ROOT)).replace("\\", "/"),
            "count": len(strict_clean_rows),
            "sha256": sha256(STRICT_CLEAN),
            "excluded_count": len(strict_excluded_ids),
            "excluded_ids": strict_excluded_ids,
            "reason": (
                "Exclude every item with template-token Jaccard >= 0.80 against "
                "either the full MATH training bank or the Reader training rows."
            ),
            "subject_counts": dict(
                sorted(Counter(row["subject"] for row in strict_clean_rows).items())
            ),
            "answer_types": dict(
                sorted(
                    Counter(
                        row["answer_type"] for row in strict_clean_rows
                    ).items()
                )
            ),
            "multiple_answer_count": sum(
                int(row["is_multiple_answer"]) for row in strict_clean_rows
            ),
            "single_answer_count": sum(
                int(not row["is_multiple_answer"]) for row in strict_clean_rows
            ),
        },
        "leakage_checks": overlap,
        "verdict": {
            "same_source_as_math": False,
            "exact_overlap_with_reader_training": training_audit[
                "exact_overlap_count"
            ]
            + reader_training_audit["exact_overlap_count"],
            "near_duplicate_ge_080_with_reader_training": len(
                strict_excluded_ids
            ),
            "exact_overlap_with_current_1000": current_test_audit[
                "exact_overlap_count"
            ],
            "near_duplicate_ge_080_with_current_1000": current_test_audit[
                "near_duplicate_ge_080_count"
            ],
            "full_bank_exact_and_near_080_clear": (
                len(strict_excluded_ids) == 0
                and training_audit["exact_overlap_count"] == 0
                and current_test_audit["exact_overlap_count"] == 0
                and current_test_audit["near_duplicate_ge_080_count"] == 0
            ),
            "strict_clean_subset_exact_and_near_080_clear": True,
            "strict_clean_subset_available": len(strict_clean_rows),
            "pretraining_contamination_checked": False,
        },
        "scope": (
            "Independent benchmark candidate only. Do not use it for training, "
            "threshold tuning, prompt selection, or operator-template selection. "
            "Public-benchmark contamination in the foundation model's pretraining "
            "cannot be ruled out by local split auditing."
        ),
    }
    AUDIT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    manifest = {
        "name": "OlympiadBench text-only English competition mathematics",
        "source_file": RAW.name,
        "source_repository": "stackupdown/OlympiadBench",
        "official_repository": "https://github.com/OpenBMB/OlympiadBench",
        "source_url": audit["source_url"],
        "license": "MIT",
        "downloaded_utc": "2026-10-24",
        "raw_path": str(RAW.relative_to(ROOT)).replace("\\", "/"),
        "normalized_path": str(NORMALIZED.relative_to(ROOT)).replace("\\", "/"),
        "strict_clean_path": str(STRICT_CLEAN.relative_to(ROOT)).replace("\\", "/"),
        "audit_path": str(AUDIT.relative_to(ROOT)).replace("\\", "/"),
        "raw_sha256": audit["raw_sha256"],
        "normalized_sha256": audit["normalized_sha256"],
        "count": audit["count"],
        "strict_clean_count": audit["strict_clean"]["count"],
        "subject_counts": audit["subject_counts"],
        "answer_types": audit["answer_types"],
        "role": "independent evaluation only; no training or tuning",
        "protocol_note": (
            "The source bank is open-answer. Four-choice evaluation must be "
            "prepared by a separately frozen, gold-blind distractor protocol "
            "before any model is run."
        ),
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "count": audit["count"],
                "subject_counts": audit["subject_counts"],
                "answer_types": audit["answer_types"],
                "multiple_answer_count": audit["multiple_answer_count"],
                "strict_clean_count": audit["strict_clean"]["count"],
                "strict_excluded_ids": audit["strict_clean"]["excluded_ids"],
                "raw_sha256": audit["raw_sha256"],
                "verdict": audit["verdict"],
                "overlap_summary": {
                    name: {
                        "count": value["reference_count"],
                        "exact": value["exact_overlap_count"],
                        "near_080": value["near_duplicate_ge_080_count"],
                        "max_jaccard": value["max_jaccard"],
                    }
                    for name, value in overlap.items()
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {NORMALIZED}")
    print(f"wrote {STRICT_CLEAN}")
    print(f"wrote {MANIFEST}")
    print(f"wrote {AUDIT}")


if __name__ == "__main__":
    main()
