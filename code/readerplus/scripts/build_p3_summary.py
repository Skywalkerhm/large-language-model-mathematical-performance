from __future__ import annotations

import json
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
AUDIT = REPORTS / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def mcnemar(a: list[int], b: list[int]) -> dict:
    n11 = sum(1 for x, y in zip(a, b) if x and y)
    n10 = sum(1 for x, y in zip(a, b) if x and not y)
    n01 = sum(1 for x, y in zip(a, b) if not x and y)
    n00 = sum(1 for x, y in zip(a, b) if not x and not y)
    p = binomtest(n10, n10 + n01, 0.5).pvalue if n10 + n01 else 1.0
    return {"both": n11, "only_a": n10, "only_b": n01, "both_wrong": n00,
            "diff_pp": round((n10 - n01) / len(a) * 100, 2), "p": round(float(p), 6)}


def main() -> None:
    ab = records_from(AUDIT / "MATCHED_AB_P3_200.json")
    rq3 = records_from(REPORTS / "READERPLUS_P3_RQ3_200.json")
    t40 = records_from(REPORTS / "READERPLUS_P3_1024_T40.json")
    force = records_from(REPORTS / "READERPLUS_P3_1024_FORCE_SLOW.json")

    n = len(rq3)
    rp_by_id = {r["id"]: r for r in t40}
    force_by_id = {r["id"]: r for r in force}
    ids = [r["id"] for r in rq3 if r["id"] in rp_by_id and r["id"] in force_by_id]

    def rate(vals):
        return round(sum(vals) / len(vals) * 100, 2)

    A = [int(r["A"]["strict_correct"]) for r in rq3]
    Ae = [int(r["A"]["e2e_correct"]) for r in rq3]
    mask = [int(r["A_masked"]["memorization_signal"]) for r in rq3]
    Bd = [int(r["B_direct_base"]["correct"]) for r in rq3]
    Br = [int(r["B_reason_base"]["strict_correct"]) for r in rq3]
    Brn = [int(r["B_reason_near"]["strict_correct"]) for r in rq3]
    Cb = [int(r["C_base"]["correct"]) for r in rq3]
    Cn = [int(r["C_near"]["correct"]) for r in rq3]
    RP = [int(rp_by_id[i]["correct"]) for i in ids]
    RPn_values = [int(rp_by_id[i]["correct"]) for i in ids]

    # matched A/B
    Aq = [int(r["A_no_options"]["strict_correct"]) for r in ab]
    Bq = [int(r["B_with_options"]["strict_correct"]) for r in ab]
    Aqe = [int(r["A_no_options"]["e2e_correct"]) for r in ab]
    Bqe = [int(r["B_with_options"]["e2e_correct"]) for r in ab]

    # threshold sweep
    sweep = []
    for t in [0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
        correct = 0
        fast_n = 0
        for i in ids:
            conf = rp_by_id[i]["reader_no"]["confidence"]
            gold = rp_by_id[i]["gold_index"]
            if conf >= t:
                final = rp_by_id[i]["reader_no"]["answer_index"]
                fast_n += 1
            else:
                final = force_by_id[i]["final_index"]
            correct += int(final == gold)
        sweep.append({"threshold": t, "fast": fast_n, "slow": len(ids) - fast_n,
                      "correct": correct, "accuracy": round(correct / len(ids) * 100, 2)})

    result = {
        "n": n,
        "matched_AB": {
            "A_strict": rate(Aq), "B_strict": rate(Bq),
            "A_e2e": rate(Aqe), "B_e2e": rate(Bqe),
            "mcnemar_strict": mcnemar(Aq, Bq),
        },
        "rq3": {
            "A_strict": rate(A), "A_e2e": rate(Ae), "A_masked": rate(mask),
            "B_direct": rate(Bd), "B_reason": rate(Br), "B_reason_near": rate(Brn),
            "C_reader": rate(Cb), "C_reader_near": rate(Cn),
            "ReaderPlus_t40": rate(RP),
            "RQ1": mcnemar(Br, A),
            "RQ2a": mcnemar(Cb, Bd),
            "RQ2b": mcnemar(RP, Bd),
            "RQ2c": mcnemar(RP, Cb),
            "RQ3_Breason_near_vs_base": mcnemar(Brn, Br),
            "RQ3_Creader_near_vs_base": mcnemar(Cn, Cb),
        },
        "force_slow": {
            "correct": sum(int(r["correct"]) for r in force),
            "n": len(force),
            "accuracy": rate([int(r["correct"]) for r in force]),
        },
        "threshold_sweep": sweep,
    }
    (AUDIT / "P3_SUMMARY.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# Phase 3 独立验证汇总（HOLDOUT200）", ""]
    m = result["matched_AB"]
    lines += ["## 匹配 A'/B'", "",
              f"- A' strict {m['A_strict']}%，B' strict {m['B_strict']}%（p={m['mcnemar_strict']['p']}）",
              f"- A' e2e {m['A_e2e']}%，B' e2e {m['B_e2e']}%", ""]
    r = result["rq3"]
    lines += ["## 原协议", "",
              "| 条件 | 准确率 |", "|---|---:|",
              f"| A strict | {r['A_strict']}% |",
              f"| A e2e | {r['A_e2e']}% |",
              f"| B-direct | {r['B_direct']}% |",
              f"| B-reason | {r['B_reason']}% |",
              f"| C-ReaderV3 | {r['C_reader']}% |",
              f"| ReaderPlus-1024 t=0.40 | {r['ReaderPlus_t40']}% |",
              f"| 掩码命中 | {r['A_masked']}% |", ""]
    lines += ["## 关键比较", "",
              "| 比较 | 差值 | p |", "|---|---:|---:|",
              f"| RQ1 B-reason − A | {r['RQ1']['diff_pp']}pp | {r['RQ1']['p']} |",
              f"| RQ2a C-Reader − B-direct | {r['RQ2a']['diff_pp']}pp | {r['RQ2a']['p']} |",
              f"| RQ2b ReaderPlus − B-direct | {r['RQ2b']['diff_pp']}pp | {r['RQ2b']['p']} |",
              f"| RQ2c ReaderPlus − C-Reader | {r['RQ2c']['diff_pp']}pp | {r['RQ2c']['p']} |",
              f"| RQ3 B-reason near − base | {r['RQ3_Breason_near_vs_base']['diff_pp']}pp | {r['RQ3_Breason_near_vs_base']['p']} |",
              f"| RQ3 C-Reader near − base | {r['RQ3_Creader_near_vs_base']['diff_pp']}pp | {r['RQ3_Creader_near_vs_base']['p']} |",
              ""]
    lines += ["## 阈值曲线", "", "| 阈值 | fast | slow | 准确率 |", "|---:|---:|---:|---:|"]
    for s in sweep:
        lines.append(f"| {s['threshold']} | {s['fast']} | {s['slow']} | {s['accuracy']}% |")
    lines += ["", f"force-slow 全慢路径：{result['force_slow']['accuracy']}%（{result['force_slow']['correct']}/{result['force_slow']['n']}）"]
    (AUDIT / "P3_SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
