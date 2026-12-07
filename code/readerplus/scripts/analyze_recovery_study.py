from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

from scipy.stats import binomtest, ttest_1samp


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study_recovery_core_v1"
DEV = STUDY / "development"
OUT = DEV / "tables"
OUT.mkdir(parents=True, exist_ok=True)
BOOTSTRAP_SEED = 2026103104

A, B, C, D = "DRAFT_OPT_32", "DRAFT_NOOPT_32", "EMPTY_OPT_32", "EMPTY_NOOPT_32"
E, F = "TEXT_OPT_32", "TEXT_NOOPT_32"
A5, B5, C5, D5 = "DRAFT_OPT_512", "DRAFT_NOOPT_512", "EMPTY_OPT_512", "EMPTY_NOOPT_512"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def mcnemar(x: list[int], y: list[int]) -> dict:
    n10 = sum(1 for a, b in zip(x, y) if a and not b)
    n01 = sum(1 for a, b in zip(x, y) if not a and b)
    p = binomtest(n10, n10 + n01, 0.5).pvalue if n10 + n01 else 1.0
    return {"n10": n10, "n01": n01, "diff": (n10 - n01) / len(x) if x else 0.0,
            "p": float(p), "n": len(x)}


def paired_ci(x: list[int], y: list[int], rng: random.Random, reps: int = 10000) -> tuple[float, float]:
    diffs = [a - b for a, b in zip(x, y)]
    n = len(diffs)
    means = []
    for _ in range(reps):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo = means[int(0.025 * reps)]
    hi = means[int(0.975 * reps) - 1]
    return lo, hi


def holm(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out = {}
    prev = 0.0
    for i, (k, p) in enumerate(items):
        v = min(1.0, (m - i) * p)
        prev = max(prev, v)
        out[k] = prev
    return out


def main() -> None:
    rows = read_jsonl(DEV / "completion_runs.jsonl")
    by_q = defaultdict(dict)
    for r in rows:
        by_q[r["question_id"]][r["condition_id"]] = int(r["correct"])
    qids = sorted(q for q, m in by_q.items() if all(k in m for k in (A, B, C, D, E, F, A5, B5, C5, D5)))
    rng = random.Random(BOOTSTRAP_SEED)

    def col(k):
        return [by_q[q][k] for q in qids]

    A_, B_, C_, D_, E_, F_ = col(A), col(B), col(C), col(D), col(E), col(F)
    A5_, B5_, C5_, D5_ = col(A5), col(B5), col(C5), col(D5)

    def rate(v):
        return round(sum(v) / len(v) * 100, 2) if v else None

    def pair_block(x, y, name):
        m = mcnemar(x, y)
        lo, hi = paired_ci(x, y, rng)
        return {"name": name, "n": m["n"], "n10": m["n10"], "n01": m["n01"],
                "diff_pp": round(m["diff"] * 100, 2),
                "ci95_pp": [round(lo * 100, 2), round(hi * 100, 2)],
                "p": m["p"]}

    # interaction I = (A-B) - (C-D), per-question
    inter32 = [ (by_q[q][A] - by_q[q][B]) - (by_q[q][C] - by_q[q][D]) for q in qids ]
    inter512 = [ (by_q[q][A5] - by_q[q][B5]) - (by_q[q][C5] - by_q[q][D5]) for q in qids ]
    def mean_ci(vals, rng):
        n = len(vals)
        means = []
        for _ in range(10000):
            sample = [vals[rng.randrange(n)] for _ in range(n)]
            means.append(sum(sample) / n)
        means.sort()
        return sum(vals)/n, means[249], means[9749]
    m32, lo32, hi32 = mean_ci(inter32, rng)
    m512, lo512, hi512 = mean_ci(inter512, rng)
    t32 = ttest_1samp(inter32, 0.0) if len(set(inter32)) > 1 else None
    t512 = ttest_1samp(inter512, 0.0) if len(set(inter512)) > 1 else None

    core = {
        "G32=A-C": pair_block(A_, C_, "G32"),
        "Delta32=A-B": pair_block(A_, B_, "Delta32"),
        "I32": {"name": "I32", "n": len(qids), "diff_pp": round(m32*100, 2),
                "ci95_pp": [round(lo32*100, 2), round(hi32*100, 2)],
                "p": float(t32.pvalue) if t32 else 1.0},
    }
    holm_core = holm({k: v["p"] for k, v in core.items()})

    length = {
        "A-E": pair_block(A_, E_, "A-E"),
        "E-C": pair_block(E_, C_, "E-C"),
        "E-F_minus_C-D": pair_block([a-b for a,b in zip(E_,F_)], [c-d for c,d in zip(C_,D_)], "E-F vs C-D"),
        "A-B_minus_E-F": pair_block([a-b for a,b in zip(A_,B_)], [e-f for e,f in zip(E_,F_)], "A-B vs E-F"),
    }
    budget = {
        "G32-G512": pair_block(A_, [by_q[q][A5] for q in qids], "G32-G512 (A)"),
        "Delta32-Delta512": pair_block(B_, [by_q[q][B5] for q in qids], "Delta32-Delta512 (B)"),
        "I32-I512": {"name": "I32-I512", "n": len(qids),
                     "diff_pp": round((m32-m512)*100, 2)},
    }
    long_budget = {
        "G512=A512-C512": pair_block(A5_, C5_, "G512"),
        "Delta512=A512-B512": pair_block(A5_, B5_, "Delta512"),
        "I512": {"name": "I512", "n": len(qids), "diff_pp": round(m512*100, 2),
                 "ci95_pp": [round(lo512*100, 2), round(hi512*100, 2)],
                 "p": float(t512.pvalue) if t512 else 1.0},
    }

    result = {
        "n_questions": len(qids),
        "absolute": {k: rate(v) for k, v in [("A", A_), ("B", B_), ("C", C_), ("D", D_),
                                             ("E", E_), ("F", F_), ("A512", A5_), ("B512", B5_),
                                             ("C512", C5_), ("D512", D5_)]},
        "core": core,
        "core_holm": holm_core,
        "length_family": length,
        "budget_family": budget,
        "long_budget_family": long_budget,
        "note": "All CIs are paired bootstrap 95% percentile intervals, 10,000 reps, seed 2026103104. Interaction CIs use per-question differences.",
    }
    (OUT / "recovery_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# 固定草稿选项补全：开发集结果", "", f"完整 10 条件题数：{len(qids)}", "",
             "## 条件准确率", "", "| 条件 | 准确率 |", "|---|---:|"]
    for k, v in result["absolute"].items():
        lines.append(f"| {k} | {v}% |")
    lines += ["", "## 核心族（Holm）", "", "| 比较 | 差值 | 95%CI | p | Holm p |",
              "|---|---:|---|---:|---:|"]
    for k, v in core.items():
        ci = v.get("ci95_pp", "-")
        lines.append(f"| {k} | {v['diff_pp']}pp | {ci} | {round(v['p'],6)} | {round(holm_core[k],6)} |")
    lines += ["", "## 长度族", "", "| 比较 | 差值 | 95%CI | p |", "|---|---:|---|---:|"]
    for k, v in length.items():
        lines.append(f"| {k} | {v['diff_pp']}pp | {v.get('ci95_pp','-')} | {round(v['p'],6)} |")
    lines += ["", "## 预算族", "", "| 比较 | 差值 | 95%CI | p |", "|---|---:|---|---:|"]
    for k, v in budget.items():
        lines.append(f"| {k} | {v['diff_pp']}pp | {v.get('ci95_pp','-')} | {round(v.get('p',1.0),6)} |")
    lines += ["", "## 长预算族", "", "| 比较 | 差值 | 95%CI | p |", "|---|---:|---|---:|"]
    for k, v in long_budget.items():
        lines.append(f"| {k} | {v['diff_pp']}pp | {v.get('ci95_pp','-')} | {round(v.get('p',1.0),6)} |")
    (OUT / "recovery_results.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
