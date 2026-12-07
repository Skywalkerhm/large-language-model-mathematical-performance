from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def newcombe_diff_ci(
    n11: int, n10: int, n01: int, n00: int, z: float = 1.96
) -> tuple[float, float, float]:
    n = n11 + n10 + n01 + n00
    if n == 0:
        return (0.0, 0.0, 0.0)
    p1 = (n11 + n10) / n
    p2 = (n11 + n01) / n
    diff = p1 - p2
    l1, u1 = wilson(n11 + n10, n, z)
    l2, u2 = wilson(n11 + n01, n, z)
    lower = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    upper = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return (diff, lower, upper)


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    adjusted = {}
    prev = 0.0
    for i, (name, p) in enumerate(items):
        val = min(1.0, (m - i) * p)
        prev = max(prev, val)
        adjusted[name] = prev
    return adjusted


def main() -> None:
    rescored = {
        r["id"]: r
        for r in json.loads((OUT / "RESCORED_1000.json").read_text(encoding="utf-8"))["records"]
    }
    rq3 = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json") + read_jsonl(
        REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl"
    )
    rp = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json")
        + records_from(REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json")
    }
    dev_ids = {r["id"] for r in records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")}

    rows = []
    for r in rq3:
        i = r["id"]
        s = rescored[i]["new"]
        rows.append(
            {
                "id": i,
                "split": "DEV200" if i in dev_ids else "HOLDOUT800",
                "subject": r["subject"],
                "A_strict": s["A_strict"],
                "A_e2e": s["A_e2e"],
                "A_masked_mem": s["A_masked_strict"],
                "B_direct_base": s["B_direct_base"],
                "B_reason_base_strict": s["B_reason_base_strict"],
                "B_reason_near_strict": s["B_reason_near_strict"],
                "C_base": s["C_base"],
                "C_near": s["C_near"],
                "ReaderPlus_base": rp[i]["correct"],
                "ReaderPlus_near": int(
                    next(
                        x["correct"]
                        for x in records_from(REPORTS / "READERPLUS_200_READERPLUS1024_NEAR.json")
                        + records_from(REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_NEAR.json")
                        if x["id"] == i
                    )
                ),
            }
        )

    metrics = [
        "A_strict",
        "A_e2e",
        "A_masked_mem",
        "B_direct_base",
        "B_reason_base_strict",
        "B_reason_near_strict",
        "C_base",
        "C_near",
        "ReaderPlus_base",
        "ReaderPlus_near",
    ]

    def table(rs):
        out = {}
        for m in metrics:
            vals = [x[m] for x in rs if x[m] is not None]
            k, n = sum(vals), len(vals)
            lo, hi = wilson(k, n)
            out[m] = {"correct": k, "n": n, "rate": round(k / n * 100, 2) if n else None,
                      "wilson95": [round(lo * 100, 2), round(hi * 100, 2)]}
        return out

    splits = {
        "DEV200": [r for r in rows if r["split"] == "DEV200"],
        "HOLDOUT800": [r for r in rows if r["split"] == "HOLDOUT800"],
        "ALL1000": rows,
    }
    tables = {name: table(rs) for name, rs in splits.items()}

    def pairs(rs, a, b):
        usable = [r for r in rs if r[a] is not None and r[b] is not None]
        n11 = sum(1 for r in usable if r[a] and r[b])
        n10 = sum(1 for r in usable if r[a] and not r[b])
        n01 = sum(1 for r in usable if not r[a] and r[b])
        n00 = sum(1 for r in usable if not r[a] and not r[b])
        diff, lo, hi = newcombe_diff_ci(n11, n10, n01, n00)
        p = binomtest(n10, n10 + n01, 0.5).pvalue if n10 + n01 else 1.0
        return {
            "n": len(usable),
            "both_correct": n11,
            "only_a": n10,
            "only_b": n01,
            "both_wrong": n00,
            "diff_pp": round(diff * 100, 2),
            "diff_ci95_pp": [round(lo * 100, 2), round(hi * 100, 2)],
            "mcnemar_p": round(float(p), 6),
        }

    comparisons = {
        "RQ1_Breason_vs_A": ("B_reason_base_strict", "A_strict"),
        "RQ2a_Creader_vs_Bdirect": ("C_base", "B_direct_base"),
        "RQ2b_ReaderPlus_vs_Bdirect": ("ReaderPlus_base", "B_direct_base"),
        "RQ2c_ReaderPlus_vs_Creader": ("ReaderPlus_base", "C_base"),
    }
    primary_p = {}
    stats = {}
    for split, rs in splits.items():
        stats[split] = {}
        for name, (a, b) in comparisons.items():
            res = pairs(rs, a, b)
            stats[split][name] = res
            if split == "HOLDOUT800":
                primary_p[name] = res["mcnemar_p"]
        # Convention: pair (a, b) reports a - b. For RQ3 we report near - base.
        stats[split]["RQ3_Breason_near_vs_base"] = pairs(
            rs, "B_reason_near_strict", "B_reason_base_strict"
        )
        stats[split]["RQ3_ReaderPlus_near_vs_base"] = pairs(
            rs, "ReaderPlus_near", "ReaderPlus_base"
        )
        stats[split]["RQ3_Creader_near_vs_base"] = pairs(rs, "C_near", "C_base")

    holm_p = holm(primary_p)

    result = {
        "note": "A values use the P1-3 rescored scorer; B/C use index judgments.",
        "tables": tables,
        "comparisons": stats,
        "holm_primary_holdout": holm_p,
    }
    (OUT / "SPLIT_TABLES_AND_STATS.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = ["# DEV / HOLDOUT 分表与统计（P1-5 / P1-6）", ""]
    for name in ["DEV200", "HOLDOUT800", "ALL1000"]:
        t = tables[name]
        n = t["A_strict"]["n"]
        lines.append(f"## {name}（n={n}）")
        lines.append("")
        lines.append("| 条件 | 正确/分母 | 准确率 | Wilson 95% |")
        lines.append("|---|---:|---:|---|")
        for m in metrics:
            v = t[m]
            lines.append(
                f"| {m} | {v['correct']}/{v['n']} | {v['rate']}% | "
                f"[{v['wilson95'][0]}, {v['wilson95'][1]}] |"
            )
        lines.append("")
    lines.append("## 配对比较（HOLDOUT800）")
    lines.append("")
    lines.append("| 比较 | 共同对 | 仅前者 | 仅后者 | 共同错 | 差值(pp) | 差值95%CI | McNemar p | Holm p |")
    lines.append("|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for name, v in stats["HOLDOUT800"].items():
        hp = holm_p.get(name, "-")
        lines.append(
            f"| {name} | {v['both_correct']} | {v['only_a']} | {v['only_b']} | "
            f"{v['both_wrong']} | {v['diff_pp']} | {v['diff_ci95_pp']} | "
            f"{v['mcnemar_p']} | {hp} |"
        )
    (OUT / "SPLIT_TABLES_AND_STATS.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({"tables": {k: v["A_strict"] for k, v in tables.items()},
                      "holm_primary_holdout": holm_p}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
