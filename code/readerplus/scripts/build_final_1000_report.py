from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def mcnemar(a_correct: list[int], b_correct: list[int]) -> tuple[int, int, float]:
    only_a = sum(1 for a, b in zip(a_correct, b_correct) if a and not b)
    only_b = sum(1 for a, b in zip(a_correct, b_correct) if b and not a)
    total = only_a + only_b
    p = binomtest(only_a, total, 0.5).pvalue if total else 1.0
    return only_a, only_b, round(float(p), 4)


def main() -> None:
    # RQ3: DEV200 + HOLDOUT800
    dev_rq3 = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")
    hold_rq3 = read_jsonl(REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl")
    rq3 = {r["id"]: r for r in dev_rq3 + hold_rq3}

    rp_base = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json")
        + records_from(REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json")
    }
    rp_near = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_200_READERPLUS1024_NEAR.json")
        + records_from(REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_NEAR.json")
    }

    ids = [i for i in rq3 if i in rp_base and i in rp_near]
    n = len(ids)

    def acc(fn) -> float:
        return round(sum(int(fn(i)) for i in ids) / n * 100, 2) if n else 0.0

    def series(fn) -> list[int]:
        return [int(fn(i)) for i in ids]

    a = series(lambda i: rq3[i]["A"]["strict_correct"])
    a_e2e = series(lambda i: rq3[i]["A"]["e2e_correct"])
    mask = series(lambda i: rq3[i]["A_masked"]["memorization_signal"])
    bd_b = series(lambda i: rq3[i]["B_direct_base"]["correct"])
    bd_n = series(lambda i: rq3[i]["B_direct_near"]["correct"])
    br_b = series(lambda i: rq3[i]["B_reason_base"]["strict_correct"])
    br_n = series(lambda i: rq3[i]["B_reason_near"]["strict_correct"])
    c_b = series(lambda i: rq3[i]["C_base"]["correct"])
    c_n = series(lambda i: rq3[i]["C_near"]["correct"])
    rp_b = series(lambda i: rp_base[i]["correct"])
    rp_n = series(lambda i: rp_near[i]["correct"])

    def rate(s: list[int]) -> float:
        return round(sum(s) / n * 100, 2) if n else 0.0

    comparisons = {}
    for name, x, y in [
        ("RQ1_Breason_vs_A", br_b, a),
        ("RQ2a_Creader_vs_Bdirect", c_b, bd_b),
        ("RQ2b_ReaderPlus_vs_Bdirect", rp_b, bd_b),
        ("RQ2c_ReaderPlus_vs_Creader", rp_b, c_b),
        ("RQ3_Breason_base_vs_near", br_b, br_n),
        ("RQ3_ReaderPlus_base_vs_near", rp_b, rp_n),
        ("RQ3_Creader_base_vs_near", c_b, c_n),
    ]:
        only_x, only_y, p = mcnemar(x, y)
        comparisons[name] = {
            "x_rate": rate(x),
            "y_rate": rate(y),
            "only_x": only_x,
            "only_y": only_y,
            "mcnemar_p": p,
        }

    by_subject = defaultdict(lambda: defaultdict(int))
    for i in ids:
        s = rq3[i]["subject"]
        by_subject[s]["n"] += 1
        by_subject[s]["A"] += int(rq3[i]["A"]["strict_correct"])
        by_subject[s]["B_reason"] += int(rq3[i]["B_reason_base"]["strict_correct"])
        by_subject[s]["C_reader"] += int(rq3[i]["C_base"]["correct"])
        by_subject[s]["ReaderPlus"] += int(rp_base[i]["correct"])

    summary = {
        "joined_count": n,
        "dev_rq3": len(dev_rq3),
        "holdout_rq3": len(hold_rq3),
        "rp_base": len(rp_base),
        "rp_near": len(rp_near),
        "conditions": {
            "A_strict": rate(a),
            "A_e2e": rate(a_e2e),
            "A_masked_mem": rate(mask),
            "B_direct_base": rate(bd_b),
            "B_direct_near": rate(bd_n),
            "B_reason_base_strict": rate(br_b),
            "B_reason_near_strict": rate(br_n),
            "C_reader_base": rate(c_b),
            "C_reader_near": rate(c_n),
            "ReaderPlus1024_base": rate(rp_b),
            "ReaderPlus1024_near": rate(rp_n),
        },
        "comparisons": comparisons,
        "by_subject": {
            s: {
                "n": v["n"],
                "A_strict": round(v["A"] / v["n"] * 100, 2),
                "B_reason_strict": round(v["B_reason"] / v["n"] * 100, 2),
                "C_reader": round(v["C_reader"] / v["n"] * 100, 2),
                "ReaderPlus1024": round(v["ReaderPlus"] / v["n"] * 100, 2),
            }
            for s, v in sorted(by_subject.items())
        },
    }
    out = REPORTS / "FINAL_1000_MODEL_COMPARISON.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
