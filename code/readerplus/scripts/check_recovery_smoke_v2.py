from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from recovery_v2_scoring import score_final_answer  # noqa: E402
V2 = ROOT / "study_recovery_core_v2"
RUNS = V2 / "checks" / "smoke_runs.jsonl"
OUT_JSON = V2 / "checks" / "smoke_check.json"
OUT_MD = V2 / "checks" / "smoke_check.md"

EXPECTED_CONDITIONS = [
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


def main() -> None:
    rows = read_jsonl(RUNS)
    questions = {}
    for path in (V2 / "development" / "questions.jsonl",):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                questions[row["question_id"]] = row
    by_condition: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        scored = score_final_answer(
            row["raw_generated_text"],
            questions[row["question_id"]]["reference_answer"],
        )
        row["submission_valid"] = scored["submission_valid"]
        row["answer_line_only"] = scored["answer_line_only"]
        row["valid_final"] = scored["prediction"] is not None
        row["correct"] = scored["correct"]
        row["parsed_final_answer"] = (
            scored["prediction"].latex
            if scored["prediction"] is not None
            else None
        )
        by_condition[row["condition_id"]].append(row)

    condition_results = []
    failures = []
    for condition in EXPECTED_CONDITIONS:
        condition_rows = by_condition[condition]
        n = len(condition_rows)
        submissions = sum(bool(row["submission_valid"]) for row in condition_rows)
        parsed = sum(bool(row["valid_final"]) for row in condition_rows)
        correct = sum(bool(row["correct"]) for row in condition_rows)
        length = sum(row["stop_reason"] == "length" for row in condition_rows)
        answer_line_only = sum(bool(row["answer_line_only"]) for row in condition_rows)
        submission_rate = submissions / n if n else 0.0
        parse_rate = parsed / n if n else 0.0
        length_rate = length / n if n else 0.0
        passed = n == 10 and submission_rate >= 0.9 and length_rate < 0.2
        if not passed:
            failures.append(
                {
                    "condition_id": condition,
                    "n": n,
                    "submission_rate": submission_rate,
                    "length_rate": length_rate,
                }
            )
        condition_results.append(
            {
                "condition_id": condition,
                "n": n,
                "submissions": submissions,
                "submission_rate": round(submission_rate, 4),
                "parsed": parsed,
                "parse_rate": round(parse_rate, 4),
                "parser_failures": submissions - parsed,
                "correct": correct,
                "accuracy": round(correct / n, 4) if n else 0.0,
                "length_stops": length,
                "length_rate": round(length_rate, 4),
                "answer_line_only": answer_line_only,
                "answer_line_only_rate": round(answer_line_only / n, 4) if n else 0.0,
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
                "samples": [
                    {
                        "question_id": row["question_id"],
                        "raw_generated_text": row["raw_generated_text"],
                        "parsed_final_answer": row["parsed_final_answer"],
                        "stop_reason": row["stop_reason"],
                    }
                    for row in condition_rows[:2]
                ],
            }
        )

    status = "pass" if len(rows) == 100 and not failures else "fail"
    result = {
        "status": status,
        "total_runs": len(rows),
        "expected_runs": 100,
        "stop_reason_counts": dict(Counter(row["stop_reason"] for row in rows)),
        "conditions": condition_results,
        "failures": failures,
        "gate": {
            "required_n_per_condition": 10,
            "required_submission_rate": 0.9,
            "maximum_length_rate": 0.2,
        },
    }
    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# Recovery v2 smoke check",
        "",
        f"- Status: **{status.upper()}**",
        f"- Runs: {len(rows)}/100",
        f"- Gate: each condition n=10, format-valid final submission >= 90%, length_stop < 20%",
        "",
        "| Condition | Submit | Submit rate | Parsed | Correct | Length stop | Mean out tokens | Mean s | Pass |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in condition_results:
        lines.append(
            f"| {row['condition_id']} | {row['submissions']}/{row['n']} | "
            f"{row['submission_rate'] * 100:.1f}% | {row['parsed']}/{row['n']} | "
            f"{row['correct']}/{row['n']} | "
            f"{row['length_stops']}/{row['n']} | {row['mean_output_tokens']:.1f} | "
            f"{row['mean_seconds']:.2f} | {'PASS' if row['passed'] else 'FAIL'} |"
        )
    lines.extend(["", "## Raw samples", ""])
    for row in condition_results:
        lines.append(f"### {row['condition_id']}")
        lines.append("")
        for sample in row["samples"]:
            lines.append(f"- `{sample['question_id']}` ({sample['stop_reason']}):")
            lines.append("```text")
            lines.append(sample["raw_generated_text"])
            lines.append("```")
        lines.append("")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
