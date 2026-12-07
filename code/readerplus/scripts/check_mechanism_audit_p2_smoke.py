from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from recovery_v2_scoring import score_final_answer  # noqa: E402

AUDIT = ROOT / "mechanism_audit_v2"
MATERIALS = AUDIT / "materials"
RAW = AUDIT / "raw"
CHECKS = AUDIT / "checks"
CONDITIONS = ["O600_OPT_32", "EMPTY_OPT_32", "OFULL_OPT_32"]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    materials = {
        row["question_id"]: row
        for row in read_jsonl(MATERIALS / "p2_materials.jsonl")
    }
    rows = read_jsonl(RAW / "p2_smoke_runs.jsonl")
    by_condition = defaultdict(list)
    for row in rows:
        scored = score_final_answer(
            row["raw_output"],
            materials[row["question_id"]]["reference_answer"],
        )
        row["format_valid"] = scored["submission_valid"]
        row["parseable"] = scored["prediction"] is not None
        row["correct"] = scored["correct"]
        by_condition[row["condition"]].append(row)
    results = []
    failures = []
    for condition in CONDITIONS:
        group = by_condition[condition]
        n = len(group)
        valid = sum(bool(row["format_valid"]) for row in group)
        length = sum(row["stop_reason"] == "length" for row in group)
        valid_rate = valid / n if n else 0.0
        length_rate = length / n if n else 0.0
        passed = n == 10 and valid_rate >= 0.9 and length_rate < 0.2
        if not passed:
            failures.append(condition)
        results.append(
            {
                "condition": condition,
                "n": n,
                "format_valid": valid,
                "format_rate": round(valid_rate, 4),
                "length_stops": length,
                "length_rate": round(length_rate, 4),
                "mean_output_tokens": round(
                    sum(row["output_tokens"] for row in group) / n, 2
                )
                if n
                else 0.0,
                "passed": passed,
            }
        )
    status = "pass" if len(rows) == 30 and not failures else "fail"
    result = {
        "status": status,
        "total_runs": len(rows),
        "expected_runs": 30,
        "stop_reason_counts": dict(
            Counter(row["stop_reason"] for row in rows)
        ),
        "conditions": results,
        "failures": failures,
    }
    (CHECKS / "p2_smoke_check.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if status != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
