from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    rq3 = {
        r["id"]: r
        for r in read_jsonl(REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl")
    }
    rp_base = {
        r["id"]: r
        for r in read_jsonl(
            REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.jsonl"
        )
    }
    rp_near = {
        r["id"]: r
        for r in read_jsonl(
            REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_NEAR.jsonl"
        )
    }

    ids = [i for i in rq3 if i in rp_base and i in rp_near]
    n = len(ids)

    def pct(fn) -> float:
        return round(sum(int(fn(i)) for i in ids) / n * 100, 2) if n else 0.0

    rows = []
    for i in ids:
        q = rq3[i]
        b = rp_base[i]
        nr = rp_near[i]
        rows.append(
            {
                "id": i,
                "subject": q["subject"],
                "A_strict": int(q["A"]["strict_correct"]),
                "A_e2e": int(q["A"]["e2e_correct"]),
                "A_masked_mem": int(q["A_masked"]["memorization_signal"]),
                "B_direct_base": int(q["B_direct_base"]["correct"]),
                "B_direct_near": int(q["B_direct_near"]["correct"]),
                "B_reason_base_strict": int(q["B_reason_base"]["strict_correct"]),
                "B_reason_near_strict": int(q["B_reason_near"]["strict_correct"]),
                "C_reader_base": int(q["C_base"]["correct"]),
                "C_reader_near": int(q["C_near"]["correct"]),
                "ReaderPlus1024_base": int(b["correct"]),
                "ReaderPlus1024_near": int(nr["correct"]),
            }
        )

    summary = {
        "joined_count": n,
        "rq3_done": len(rq3),
        "rp_base_done": len(rp_base),
        "rp_near_done": len(rp_near),
        "conditions": {
            "A_strict": pct(lambda i: rq3[i]["A"]["strict_correct"]),
            "A_e2e": pct(lambda i: rq3[i]["A"]["e2e_correct"]),
            "A_masked_mem": pct(lambda i: rq3[i]["A_masked"]["memorization_signal"]),
            "B_direct_base": pct(lambda i: rq3[i]["B_direct_base"]["correct"]),
            "B_direct_near": pct(lambda i: rq3[i]["B_direct_near"]["correct"]),
            "B_reason_base_strict": pct(lambda i: rq3[i]["B_reason_base"]["strict_correct"]),
            "B_reason_near_strict": pct(lambda i: rq3[i]["B_reason_near"]["strict_correct"]),
            "C_reader_base": pct(lambda i: rq3[i]["C_base"]["correct"]),
            "C_reader_near": pct(lambda i: rq3[i]["C_near"]["correct"]),
            "ReaderPlus1024_base": pct(lambda i: rp_base[i]["correct"]),
            "ReaderPlus1024_near": pct(lambda i: rp_near[i]["correct"]),
        },
        "note": (
            "Joined by id across RQ3 + ReaderPlus-1024 base/near. "
            "ReaderPlus-1024 is a separate pipeline; this merge prevents it "
            "from being omitted from comparisons."
        ),
    }
    out = REPORTS / "HOLDOUT800_UNIFIED_ALL_CONDITIONS.json"
    out.write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
