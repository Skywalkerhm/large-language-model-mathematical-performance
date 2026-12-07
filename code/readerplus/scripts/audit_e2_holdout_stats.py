from __future__ import annotations

import json
import math
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "reports" / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def newcombe(n11: int, n10: int, n01: int, n00: int, z: float = 1.96) -> dict:
    n = n11 + n10 + n01 + n00
    p1 = (n11 + n10) / n
    p2 = (n11 + n01) / n
    diff = p1 - p2
    l1, u1 = wilson(n11 + n10, n, z)
    l2, u2 = wilson(n11 + n01, n, z)
    lower = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    upper = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    p = binomtest(n10, n10 + n01, 0.5).pvalue if n10 + n01 else 1.0
    return {"n": n, "p_R1": round(p1 * 100, 2), "p_R0": round(p2 * 100, 2),
            "diff_pp": round(diff * 100, 2),
            "diff_ci95_pp": [round(lower * 100, 2), round(upper * 100, 2)],
            "mcnemar_p": round(float(p), 6)}


def main() -> None:
    d = json.loads((AUDIT / "E2_RECOVERY.json").read_text(encoding="utf-8"))
    recs = d["records"]
    h = [r for r in recs if r["split"] == "HOLDOUT200"]
    n = len(h)
    n11 = sum(1 for r in h if r["R0"]["correct"] and r["R1"]["correct"])
    n10 = sum(1 for r in h if r["R1"]["correct"] and not r["R0"]["correct"])
    n01 = sum(1 for r in h if r["R0"]["correct"] and not r["R1"]["correct"])
    n00 = n - n11 - n10 - n01

    ab = {r["id"]: r for r in read_jsonl(AUDIT / "MATCHED_AB_P3_200.jsonl")}
    a_strict = sum(int(r["A_no_options"]["strict_correct"]) for r in ab.values())
    non_triggered = 200 - n
    non_triggered_correct = a_strict  # all triggered drafts are wrong by definition
    overall_r0 = non_triggered_correct + n01 + n11
    overall_r1 = non_triggered_correct + n10 + n11

    result = {
        "split": "HOLDOUT200",
        "total_questions": 200,
        "triggered": n,
        "trigger_ratio_pct": round(n / 200 * 100, 2),
        "four_cell": {"both": n11, "only_R0": n01, "only_R1": n10, "neither": n00},
        "paired": newcombe(n11, n10, n01, n00),
        "full_pipeline": {
            "non_triggered": non_triggered,
            "non_triggered_correct": non_triggered_correct,
            "R0_overall_correct": overall_r0,
            "R0_overall_accuracy": round(overall_r0 / 200 * 100, 2),
            "R1_overall_correct": overall_r1,
            "R1_overall_accuracy": round(overall_r1 / 200 * 100, 2),
            "benefit_pp": round((overall_r1 - overall_r0) / 200 * 100, 2),
        },
        "prompt_consistency": {
            "original_e2e_finalize_open": "system: '...return exactly `Final answer: \\boxed{...}`'; user ends 'Final answer only.'",
            "E2_R0": "system: '...Write no explanation.'; user ends 'Return exactly `Final answer: <answer>`.'",
            "scoring": "same parser parse_math_answer in both",
            "verdict": "PROMPT DIFFERS (output format \\boxed vs <answer>); scoring identical. E2 R0 is a new recovery protocol, not identical to original A finalization.",
        },
    }
    (AUDIT / "E2_HOLDOUT_STATS.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# E2 独立 HOLDOUT 配对统计", "",
             f"- 总题数：200，触发：{n}（{n/200*100:.2f}%）",
             f"- 四格：both {n11}、only R0 {n01}、only R1 {n10}、neither {n00}",
             f"- R0：{n01+n11}/{n} = {(n01+n11)/n*100:.2f}%",
             f"- R1：{n10+n11}/{n} = {(n10+n11)/n*100:.2f}%",
             f"- 差值：{result['paired']['diff_pp']}pp，95%CI {result['paired']['diff_ci95_pp']}，McNemar p={result['paired']['mcnemar_p']}",
             "",
             "## 全 200 题流程收益", "",
             f"- 非触发题 {non_triggered} 题，A' strict 正确 {non_triggered_correct}",
             f"- R0 全流程：{overall_r0}/200 = {overall_r0/200*100:.2f}%",
             f"- R1 全流程：{overall_r1}/200 = {overall_r1/200*100:.2f}%",
             f"- 收益：{result['full_pipeline']['benefit_pp']}pp",
             "",
             "## 提示与判分一致性", "",
             f"- 原 e2e finalize_open：要求 `Final answer: \\boxed{{...}}`",
             f"- E2 R0：要求 `Final answer: <answer>`",
             f"- 判分：同为 parse_math_answer",
             f"- **判定：提示不同（输出格式不同），判分相同。E2 R0 是新恢复协议，不等同于原 A finalization。**"]
    (AUDIT / "E2_HOLDOUT_STATS.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
