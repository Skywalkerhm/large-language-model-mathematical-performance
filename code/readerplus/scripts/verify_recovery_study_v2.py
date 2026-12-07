from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "study_recovery_core_v2"
DEV = V2 / "development"
CHECKS = V2 / "checks"

CONDITIONS = [
    "DRAFT_OPT_32",
    "DRAFT_NOOPT_32",
    "EMPTY_OPT_32",
    "EMPTY_NOOPT_32",
    "TEXT_OPT_32",
    "TEXT_NOOPT_32",
    "DRAFT_OPT_512",
    "DRAFT_NOOPT_512",
    "EMPTY_OPT_512",
    "EMPTY_NOOPT_512",
]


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
    smoke = read_jsonl(CHECKS / "smoke_runs.jsonl")
    core = read_jsonl(DEV / "completion_runs.jsonl")
    diagnostic = read_jsonl(DEV / "diagnostic_runs.jsonl")
    results = json.loads(
        (DEV / "tables" / "results.json").read_text(encoding="utf-8")
    )
    smoke_check = json.loads(
        (CHECKS / "smoke_check.json").read_text(encoding="utf-8")
    )
    preflight = json.loads(
        (CHECKS / "preflight.json").read_text(encoding="utf-8")
    )

    core_keys = [(row["question_id"], row["condition_id"]) for row in core]
    condition_counts = Counter(row["condition_id"] for row in core)
    by_question: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in core:
        by_question[row["question_id"]][row["condition_id"]] = row
    paired_questions = [
        qid
        for qid, row in by_question.items()
        if all(condition in row for condition in CONDITIONS)
    ]
    budget_pairs = [
        ("DRAFT_OPT_32", "DRAFT_OPT_512"),
        ("DRAFT_NOOPT_32", "DRAFT_NOOPT_512"),
        ("EMPTY_OPT_32", "EMPTY_OPT_512"),
        ("EMPTY_NOOPT_32", "EMPTY_NOOPT_512"),
    ]
    budget_equal = all(
        bool(by_question[qid][low]["correct"])
        == bool(by_question[qid][high]["correct"])
        for qid in paired_questions
        for low, high in budget_pairs
    )
    model_hashes = {row["model_revision_hash"] for row in core}
    tokenizer_hashes = {row["tokenizer_revision_hash"] for row in core}
    submission_count = sum(bool(row["submission_valid"]) for row in core)
    line_only_count = sum(bool(row["answer_line_only"]) for row in core)
    analyzed_parsed_count = sum(
        row["parsed"] for row in results["conditions"].values()
    )
    technical_attempts = Counter(row["technical_attempt"] for row in core)
    retries = sum(bool(row["technical_attempts"]) for row in core)

    checks = {
        "smoke_status_pass": smoke_check["status"] == "pass",
        "preflight_status_pass": preflight["status"] == "pass",
        "smoke_count_100": len(smoke) == 100,
        "core_count_650": len(core) == 650,
        "diagnostic_count_65": len(diagnostic) == 65,
        "core_keys_unique": len(set(core_keys)) == 650,
        "condition_count_65_each": all(
            condition_counts[condition] == 65 for condition in CONDITIONS
        ),
        "paired_questions_65": len(paired_questions) == 65,
        "all_core_first_attempt": technical_attempts == Counter({1: 650}),
        "no_technical_retries": retries == 0,
        "all_core_format_submissions": submission_count == 650,
        "all_core_single_final_line": line_only_count == 650,
        "core_parsed_649": analyzed_parsed_count == 649,
        "single_model_hash": len(model_hashes) == 1,
        "single_tokenizer_hash": len(tokenizer_hashes) == 1,
        "budget_core_correctness_identical": budget_equal,
        "results_n_65": results["n_questions"] == 65,
        "results_core_650": results["core_runs"] == 650,
        "results_diagnostic_65": results["diagnostic_runs"] == 65,
    }
    status = "pass" if all(checks.values()) else "fail"
    output = {
        "status": status,
        "checks": checks,
        "counts": {
            "smoke": len(smoke),
            "core": len(core),
            "diagnostic": len(diagnostic),
            "paired_questions": len(paired_questions),
            "conditions": dict(condition_counts),
            "core_submissions": submission_count,
            "core_parsed": analyzed_parsed_count,
            "core_length_stops": sum(
                row["stop_reason"] == "length" for row in core
            ),
        },
        "model_revision_hash": next(iter(model_hashes)),
        "tokenizer_revision_hash": next(iter(tokenizer_hashes)),
        "sha256": {
            str(path.relative_to(V2)): digest(path)
            for path in (
                CHECKS / "smoke_runs.jsonl",
                CHECKS / "smoke_check.json",
                CHECKS / "preflight.json",
                DEV / "completion_runs.jsonl",
                DEV / "diagnostic_runs.jsonl",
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
