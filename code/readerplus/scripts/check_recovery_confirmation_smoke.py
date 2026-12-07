from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from recovery_v2_scoring import score_final_answer  # noqa: E402

STUDY = ROOT / "study_recovery_confirm_v1"
DEV = STUDY / "development"
CHECKS = STUDY / "checks"
CONDITIONS = [
    "DRAFT_OPT_32",
    "DRAFT_NOOPT_32",
    "EMPTY_OPT_32",
    "EMPTY_NOOPT_32",
]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    rows = read_jsonl(CHECKS / "smoke_runs.jsonl")
    questions = {
        row["question_id"]: row for row in read_jsonl(DEV / "questions.jsonl")
    }
    by_condition = defaultdict(list)
    for row in rows:
        scored = score_final_answer(
            row["raw_generated_text"],
            questions[row["question_id"]]["reference_answer"],
        )
        row.update(
            {
                "submission_valid": scored["submission_valid"],
                "answer_line_only": scored["answer_line_only"],
                "valid_final": scored["prediction"] is not None,
                "correct": scored["correct"],
                "parsed_final_answer": (
                    scored["prediction"].latex
                    if scored["prediction"] is not None
                    else None
                ),
            }
        )
        by_condition[row["condition_id"]].append(row)

    results = []
    failures = []
    for condition in CONDITIONS:
        condition_rows = by_condition[condition]
        n = len(condition_rows)
        submissions = sum(row["submission_valid"] for row in condition_rows)
        parsed = sum(row["valid_final"] for row in condition_rows)
        correct = sum(row["correct"] for row in condition_rows)
        length = sum(row["stop_reason"] == "length" for row in condition_rows)
        submission_rate = submissions / n if n else 0.0
        length_rate = length / n if n else 0.0
        passed = n == 10 and submission_rate >= 0.9 and length_rate < 0.2
        if not passed:
            failures.append(condition)
        results.append(
            {
                "condition_id": condition,
                "n": n,
                "submissions": submissions,
                "submission_rate": round(submission_rate, 4),
                "parsed": parsed,
                "correct": correct,
                "length_stops": length,
                "length_rate": round(length_rate, 4),
                "mean_output_tokens": round(
                    sum(row["output_token_count"] for row in condition_rows) / n, 2
                )
                if n
                else 0.0,
                "mean_seconds": round(
                    sum(row["elapsed_seconds"] for row in condition_rows) / n, 4
                )
                if n
                else 0.0,
                "passed": passed,
                "raw_samples": [
                    {
                        "question_id": row["question_id"],
                        "raw_generated_text": row["raw_generated_text"],
                        "stop_reason": row["stop_reason"],
                    }
                    for row in condition_rows[:2]
                ],
            }
        )
    status = "pass" if len(rows) == 40 and not failures else "fail"
    result = {
        "status": status,
        "total_runs": len(rows),
        "expected_runs": 40,
        "stop_reason_counts": dict(Counter(row["stop_reason"] for row in rows)),
        "conditions": results,
        "failures": failures,
        "gate": {
            "n_per_condition": 10,
            "submission_rate_min": 0.9,
            "length_rate_max_exclusive": 0.2,
        },
    }
    (CHECKS / "smoke_check.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = [
        "# Confirmation smoke check",
        "",
        f"- Status: **{status.upper()}**",
        f"- Runs: {len(rows)}/40",
        "",
        "| Condition | Submit | Parsed | Correct | Length | Mean tokens | Mean s | Pass |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in results:
        lines.append(
            f"| {row['condition_id']} | {row['submissions']}/{row['n']} | "
            f"{row['parsed']}/{row['n']} | {row['correct']}/{row['n']} | "
            f"{row['length_stops']}/{row['n']} | {row['mean_output_tokens']:.2f} | "
            f"{row['mean_seconds']:.3f} | {'PASS' if row['passed'] else 'FAIL'} |"
        )
    lines.extend(["", "## Raw samples", ""])
    for row in results:
        lines.extend([f"### {row['condition_id']}", ""])
        for sample in row["raw_samples"]:
            lines.append(
                f"- `{sample['question_id']}` ({sample['stop_reason']}): "
                f"{sample['raw_generated_text']!r}"
            )
        lines.append("")
    (CHECKS / "smoke_check.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if status != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
