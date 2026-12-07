from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from recovery_v2_scoring import score_final_answer  # noqa: E402

STUDY = ROOT / "study_recovery_mechanism_v1"
DEV = STUDY / "development"
OUT = DEV / "tables"
BOOTSTRAP_SEED = 2026103104

O = "ORIGINAL_OPT_32"
P = "PARAPHRASE_OPT_32"
M = "MUTATED_OPT_32"
CONDITIONS = [O, P, M]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def safe_rate(value: float) -> float:
    return round(value * 100, 2)


def bootstrap_ci(values: list[float], reps: int = 10000) -> list[float]:
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(values)
    means = []
    for _ in range(reps):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    return [means[249], means[9749]]


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvalues.items(), key=lambda item: item[1])
    adjusted = {}
    previous = 0.0
    for index, (key, pvalue) in enumerate(ordered):
        value = min(1.0, (len(ordered) - index) * pvalue)
        previous = max(previous, value)
        adjusted[key] = previous
    return adjusted


def binary_test(x: list[int], y: list[int], name: str) -> dict:
    n10 = sum(a == 1 and b == 0 for a, b in zip(x, y))
    n01 = sum(a == 0 and b == 1 for a, b in zip(x, y))
    pvalue = (
        float(binomtest(n10, n10 + n01, 0.5).pvalue)
        if n10 + n01
        else 1.0
    )
    differences = [a - b for a, b in zip(x, y)]
    ci = bootstrap_ci(differences)
    return {
        "comparison": name,
        "test": "exact_mcnemar",
        "n": len(x),
        "n10": n10,
        "n01": n01,
        "diff_pp": safe_rate(sum(differences) / len(differences)),
        "ci95_pp": [safe_rate(ci[0]), safe_rate(ci[1])],
        "p": pvalue,
    }


def condition_summary(rows: list[dict]) -> dict:
    n = len(rows)
    submissions = sum(row["submission_valid"] for row in rows)
    parsed = sum(row["parsed"] for row in rows)
    correct = sum(row["correct"] for row in rows)
    length = sum(row["stop_reason"] == "length" for row in rows)
    return {
        "n": n,
        "submissions": submissions,
        "submission_rate_pct": safe_rate(submissions / n),
        "parsed": parsed,
        "parse_rate_pct": safe_rate(parsed / n),
        "correct": correct,
        "accuracy_pct": safe_rate(correct / n),
        "length_stops": length,
        "mean_output_tokens": round(
            sum(row["output_token_count"] for row in rows) / n, 2
        ),
        "mean_seconds": round(
            sum(row["elapsed_seconds"] for row in rows) / n, 3
        ),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: (
                        json.dumps(row.get(key), ensure_ascii=False)
                        if isinstance(row.get(key), (list, dict))
                        else row.get(key)
                    )
                    for key in fields
                }
            )


def main() -> None:
    variants = {
        row["question_id"]: row for row in read_jsonl(DEV / "variants.jsonl")
    }
    raw = read_jsonl(DEV / "mechanism_runs.jsonl")
    if len(variants) != 60:
        raise ValueError(f"expected 60 variants, got {len(variants)}")
    if len(raw) != 180:
        raise ValueError(f"expected 180 runs, got {len(raw)}")
    runs = []
    failures = []
    for row in raw:
        variant = variants[row["question_id"]]
        scored = score_final_answer(
            row["raw_generated_text"], variant["reference_answer"]
        )
        prediction = scored["prediction"]
        normalised = {
            **row,
            "submission_valid": scored["submission_valid"],
            "parsed": prediction is not None,
            "parsed_final_answer": prediction.latex if prediction is not None else None,
            "correct": scored["correct"],
            "outcome_state": scored["outcome_state"],
        }
        runs.append(normalised)
        if prediction is None:
            failures.append(
                {
                    "question_id": row["question_id"],
                    "condition_id": row["condition_id"],
                    "raw_generated_text": row["raw_generated_text"],
                }
            )
    by_q = defaultdict(dict)
    for row in runs:
        by_q[row["question_id"]][row["condition_id"]] = row
    qids = sorted(
        qid for qid, materials in by_q.items() if all(c in materials for c in CONDITIONS)
    )
    if len(qids) != 60:
        raise ValueError("expected 60 complete triples")

    def col(condition: str) -> list[int]:
        return [int(by_q[qid][condition]["correct"]) for qid in qids]

    o, p, m = col(O), col(P), col(M)
    primary = binary_test(p, m, "P-M")
    secondary = [
        binary_test(o, m, "O-M"),
        binary_test(o, p, "O-P"),
    ]
    adjusted = holm({row["comparison"]: row["p"] for row in secondary})
    for row in secondary:
        row["holm_p"] = adjusted[row["comparison"]]
    guard_pass = secondary[1]["diff_pp"] >= -10.0
    supported = primary["p"] < 0.05 and primary["diff_pp"] > 0 and guard_pass

    combinations = Counter(
        "".join(
            "1" if by_q[qid][condition]["correct"] else "0"
            for condition in CONDITIONS
        )
        for qid in qids
    )
    changed_cases = []
    for qid in qids:
        oo = by_q[qid][O]
        pp = by_q[qid][P]
        mm = by_q[qid][M]
        if len({oo["correct"], pp["correct"], mm["correct"]}) > 1:
            changed_cases.append(
                {
                    "question_id": qid,
                    "subject": oo["subject"],
                    "original_correct": oo["correct"],
                    "paraphrase_correct": pp["correct"],
                    "mutated_correct": mm["correct"],
                    "original_prediction": oo["parsed_final_answer"],
                    "paraphrase_prediction": pp["parsed_final_answer"],
                    "mutated_prediction": mm["parsed_final_answer"],
                    "mutation_before": variants[qid]["mutation_before"],
                    "mutation_after": variants[qid]["mutation_after"],
                }
            )

    by_subject = {}
    for subject in sorted({by_q[qid][O]["subject"] for qid in qids}):
        subject_qids = [qid for qid in qids if by_q[qid][O]["subject"] == subject]
        by_subject[subject] = {
            condition: condition_summary(
                [by_q[qid][condition] for qid in subject_qids]
            )
            for condition in CONDITIONS
        }

    result = {
        "study_version": "study_recovery_mechanism_v1",
        "n_questions": len(qids),
        "n_runs": len(runs),
        "conditions": {
            condition: condition_summary(
                [row for row in runs if row["condition_id"] == condition]
            )
            for condition in CONDITIONS
        },
        "primary_test": primary,
        "secondary_tests": secondary,
        "guard": {
            "name": "O-P non-inferiority guard >= -10pp",
            "observed_o_minus_p_pp": secondary[1]["diff_pp"],
            "passed": guard_pass,
        },
        "mechanism_supported": supported,
        "combinations": [
            {"O": key[0], "P": key[1], "M": key[2], "count": count}
            for key, count in sorted(combinations.items())
        ],
        "by_subject": by_subject,
        "scoring": {
            "gold_parse_success": len(variants),
            "gold_total": len(variants),
            "parser_failures": len(failures),
        },
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "reps": 10000,
            "method": "paired percentile bootstrap",
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_csv(
        OUT / "condition_table.csv",
        [
            {"condition_id": condition, **values}
            for condition, values in result["conditions"].items()
        ],
    )
    write_csv(OUT / "tests.csv", [primary] + secondary)
    write_csv(OUT / "combinations.csv", result["combinations"])
    write_csv(OUT / "changed_cases.csv", changed_cases)
    write_csv(OUT / "parser_failures.csv", failures)

    lines = [
        "# 固定草稿数学内容机制实验结果",
        "",
        "## 设计",
        "",
        "- 60 道配对题，题目和四候选固定。",
        "- O：原草稿；P：只改自然语言、数学内容保持；M：单个关键数学关系改错。",
        "- 三条件均为 32-token 简短最终答案提交。",
        "",
        "## 条件结果",
        "",
        "| 条件 | 正确/60 | 准确率 | 格式提交 | 可解析 | 平均 token | 平均秒 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for condition in CONDITIONS:
        row = result["conditions"][condition]
        lines.append(
            f"| {condition} | {row['correct']}/60 | {row['accuracy_pct']:.2f}% | "
            f"{row['submissions']}/60 | {row['parsed']}/60 | "
            f"{row['mean_output_tokens']:.2f} | {row['mean_seconds']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## 主检验",
            "",
            f"- P−M = {primary['diff_pp']:+.2f}pp，95%CI "
            f"[{primary['ci95_pp'][0]:.2f}, {primary['ci95_pp'][1]:.2f}]，"
            f"n10={primary['n10']}，n01={primary['n01']}，p={primary['p']:.6g}。",
            "",
            "## 次要检验",
            "",
            "| 比较 | 差值 | 95%CI | n10 | n01 | p | Holm p |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for row in secondary:
        ci = row["ci95_pp"]
        lines.append(
            f"| {row['comparison']} | {row['diff_pp']:+.2f}pp | "
            f"[{ci[0]:.2f}, {ci[1]:.2f}] | {row['n10']} | {row['n01']} | "
            f"{row['p']:.6g} | {row['holm_p']:.6g} |"
        )
    lines.extend(
        [
            "",
            "## 判定",
            "",
            f"- 等义改写保护条件：O−P={secondary[1]['diff_pp']:+.2f}pp，"
            f"{'通过' if guard_pass else '未通过'} −10pp 门槛。",
            f"- 数学内容机制是否支持：**{'支持' if supported else '不支持'}**。",
            "",
            "只有当 P 显著高于 M，且 O−P 不差于 −10pp 时，才支持“关键数学关系系统性影响最终答案”。"
        ]
    )
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (STUDY / "run_status.yaml").write_text(
        "\n".join(
            [
                'status: "complete"',
                'completed_date: "2026-11-03"',
                "questions: 60",
                "mechanism_runs: 180",
                "technical_retries: 0",
                f'main_p_minus_m_pp: {primary["diff_pp"]}',
                f'main_p: {primary["p"]}',
                f'main_supported: {str(supported).lower()}',
                'final_results: "development/tables/results.json"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
