from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent.parent
SEMSTATE = WORKSPACE / "math" / "semstate_math_lab"
sys.path.insert(0, str(SEMSTATE))

from scripts.prepare_math_answer_reader_v1 import numeric_answer  # noqa: E402


RAW_TEST = SEMSTATE / "data" / "raw" / "hendrycks_math_test"
V2_DEV = ROOT / "data" / "paired_math_v2" / "DEV200.jsonl"
V2_HOLD = ROOT / "data" / "paired_math_v2" / "HOLDOUT800_SEALED.jsonl"
USED_PATHS = [
    SEMSTATE / "data" / "normalized" / "math_test_strict_1000_numeric.jsonl",
    SEMSTATE / "data" / "normalized" / "math500_five_head_numeric.jsonl",
    ROOT / "data" / "paired_math_v1" / "DEV200.jsonl",
    ROOT / "data" / "paired_math_v1" / "HOLDOUT500_SEALED.jsonl",
]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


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


def main() -> None:
    used_keys = set()
    for p in USED_PATHS + [V2_DEV, V2_HOLD]:
        if p.exists():
            for r in read_jsonl(p):
                used_keys.add(r["id"])
                used_keys.add(r.get("source_index"))
    # IDs differ across splits; also track (subject, question) via exact text.
    used_questions = set()
    for p in USED_PATHS + [V2_DEV, V2_HOLD]:
        if p.exists():
            for r in read_jsonl(p):
                used_questions.add(r["question"].strip())

    con = duckdb.connect()
    seen = set()
    remaining = Counter()
    for parquet in sorted(RAW_TEST.rglob("*.parquet")):
        subject = parquet.parent.name
        rows = con.execute(
            "SELECT problem, solution FROM read_parquet(?)", [parquet.as_posix()]
        ).fetchall()
        for problem, solution in rows:
            if problem.strip() in used_questions or problem in seen:
                continue
            raw = last_boxed(solution)
            if raw is None:
                continue
            if numeric_answer(raw) is None:
                continue
            seen.add(problem)
            remaining[subject] += 1
    print(json.dumps({"remaining_by_subject": dict(sorted(remaining.items())),
                      "total": sum(remaining.values())}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
