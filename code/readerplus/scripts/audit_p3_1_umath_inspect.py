from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.open_math import parse_math_answer  # noqa: E402


PARQUET = Path(
    r"C:/Users/Admin/OneDrive/app/4bapi/math/semstate_math_lab/data/raw/u_math/test-00000-of-00001.parquet"
)
OUT = ROOT / "reports" / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    con = duckdb.connect()
    rows = con.execute(
        "SELECT uuid, subject, has_image, golden_answer, problem_statement FROM read_parquet(?)",
        [PARQUET.as_posix()],
    ).fetchall()
    total = len(rows)
    no_image = [r for r in rows if not r[2]]
    subj = Counter(r[1] for r in rows)
    subj_noimg = Counter(r[1] for r in no_image)

    numeric = []
    for uuid, subject, has_image, gold, problem in no_image:
        parsed = parse_math_answer(f"Final answer: \\boxed{{{gold}}}")
        if parsed is not None:
            numeric.append(
                {
                    "uuid": uuid,
                    "subject": subject,
                    "golden_answer": gold,
                    "problem": problem,
                    "parsed_latex": parsed.latex,
                }
            )

    summary = {
        "total": total,
        "no_image": len(no_image),
        "numeric_parseable": len(numeric),
        "subjects_total": dict(sorted(subj.items())),
        "subjects_no_image": dict(sorted(subj_noimg.items())),
        "numeric_by_subject": dict(sorted(Counter(r["subject"] for r in numeric).items())),
        "sample": numeric[:5],
    }
    (OUT / "UMATH_INSPECT.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "sample"}, ensure_ascii=False, indent=2))
    for r in numeric[:3]:
        print("---")
        print(r["subject"], "| gold:", r["golden_answer"])
        print(r["problem"][:160].replace("\n", " "))


if __name__ == "__main__":
    main()
