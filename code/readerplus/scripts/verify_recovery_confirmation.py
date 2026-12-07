from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study_recovery_confirm_v1"
DEV = STUDY / "development"
CHECKS = STUDY / "checks"
CONDITIONS = {
    "DRAFT_OPT_32",
    "DRAFT_NOOPT_32",
    "EMPTY_OPT_32",
    "EMPTY_NOOPT_32",
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main() -> None:
    questions = read_jsonl(DEV / "questions.jsonl")
    primary = read_jsonl(DEV / "primary_runs.jsonl")
    sensitivity = read_jsonl(DEV / "sensitivity_runs.jsonl")
    smoke = read_jsonl(CHECKS / "smoke_runs.jsonl")
    results = json.loads(
        (DEV / "tables" / "results.json").read_text(encoding="utf-8")
    )
    preflight = json.loads(
        (CHECKS / "preflight.json").read_text(encoding="utf-8")
    )
    smoke_check = json.loads(
        (CHECKS / "smoke_check.json").read_text(encoding="utf-8")
    )
    development_ids = {
        row["question_id"]
        for row in read_jsonl(
            ROOT / "study_recovery_core_v2" / "development" / "questions.jsonl"
        )
    }
    primary_by_q = defaultdict(set)
    sensitivity_by_q = defaultdict(set)
    for row in primary:
        primary_by_q[row["question_id"]].add(row["condition_id"])
    for row in sensitivity:
        sensitivity_by_q[row["question_id"]].add(row["condition_id"])
    primary_keys = {(row["question_id"], row["condition_id"]) for row in primary}
    sensitivity_keys = {
        (row["question_id"], row["condition_id"]) for row in sensitivity
    }
    all_runs = primary + sensitivity
    model_hashes = {row["model_revision_hash"] for row in all_runs}
    tokenizer_hashes = {row["tokenizer_revision_hash"] for row in all_runs}

    checks = {
        "preflight_pass": preflight["status"] == "pass",
        "smoke_pass": smoke_check["status"] == "pass",
        "smoke_40": len(smoke) == 40,
        "strict_triggers_201": len(questions) == 201,
        "primary_792": len(primary) == 792,
        "primary_keys_unique": len(primary_keys) == 792,
        "primary_198_questions": len(primary_by_q) == 198,
        "primary_four_conditions_each": all(
            conditions == CONDITIONS for conditions in primary_by_q.values()
        ),
        "sensitivity_12": len(sensitivity) == 12,
        "sensitivity_keys_unique": len(sensitivity_keys) == 12,
        "sensitivity_3_questions": len(sensitivity_by_q) == 3,
        "sensitivity_four_conditions_each": all(
            conditions == CONDITIONS for conditions in sensitivity_by_q.values()
        ),
        "development_overlap_zero": not (
            {row["question_id"] for row in questions} & development_ids
        ),
        "all_core_first_attempt": Counter(
            row["technical_attempt"] for row in all_runs
        )
        == Counter({1: 804}),
        "no_technical_retries": all(
            not row["technical_attempts"] for row in all_runs
        ),
        "single_model_hash": len(model_hashes) == 1,
        "single_tokenizer_hash": len(tokenizer_hashes) == 1,
        "primary_n_198": results["primary"]["n_questions"] == 198,
        "sensitivity_n_201": results["sensitivity_all_strict_triggers"][
            "n_questions"
        ]
        == 201,
        "gold_parse_201": results["scoring"]["gold_parse_success"]
        == results["scoring"]["gold_total"]
        == 201,
        "has_preregistration": (STUDY / "PREREGISTRATION_CN.md").is_file(),
    }
    status = "pass" if all(checks.values()) else "fail"
    output = {
        "status": status,
        "checks": checks,
        "counts": {
            "strict_triggers": len(questions),
            "smoke": len(smoke),
            "primary": len(primary),
            "sensitivity": len(sensitivity),
            "primary_questions": len(primary_by_q),
            "sensitivity_questions": len(sensitivity_by_q),
            "primary_submissions": sum(
                row["submission_valid"] for row in primary
            ),
            "primary_length_stops": sum(
                row["stop_reason"] == "length" for row in primary
            ),
        },
        "model_revision_hash": next(iter(model_hashes)),
        "tokenizer_revision_hash": next(iter(tokenizer_hashes)),
        "sha256": {
            str(path.relative_to(STUDY)): digest(path)
            for path in (
                STUDY / "PREREGISTRATION_CN.md",
                CHECKS / "preflight.json",
                CHECKS / "smoke_check.json",
                DEV / "primary_runs.jsonl",
                DEV / "sensitivity_runs.jsonl",
                DEV / "tables" / "results.json",
                DEV / "tables" / "results.md",
            )
        },
    }
    (CHECKS / "final_verification.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if status != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
