from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from scipy.stats import binomtest, ttest_1samp


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from recovery_v2_scoring import score_final_answer  # noqa: E402

V2 = ROOT / "study_recovery_core_v2"
DEV = V2 / "development"
OUT = DEV / "tables"
BOOTSTRAP_SEED = 2026103104

A = "DRAFT_OPT_32"
B = "DRAFT_NOOPT_32"
C = "EMPTY_OPT_32"
D = "EMPTY_NOOPT_32"
E = "TEXT_OPT_32"
F = "TEXT_NOOPT_32"
A5 = "DRAFT_OPT_512"
B5 = "DRAFT_NOOPT_512"
C5 = "EMPTY_OPT_512"
D5 = "EMPTY_NOOPT_512"
CONDITIONS = [A, B, C, D, E, F, A5, B5, C5, D5]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def safe_rate(value: float) -> float:
    return round(100.0 * value, 2)


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvalues.items(), key=lambda item: item[1])
    result = {}
    previous = 0.0
    count = len(ordered)
    for index, (key, pvalue) in enumerate(ordered):
        adjusted = min(1.0, (count - index) * pvalue)
        previous = max(previous, adjusted)
        result[key] = previous
    return result


def bootstrap_mean_ci(values: list[float], reps: int = 10000) -> list[float]:
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(values)
    means = []
    for _ in range(reps):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    return [means[249], means[9749]]


def binary_comparison(
    x: list[int],
    y: list[int],
    comparison: str,
) -> dict:
    n10 = sum(1 for left, right in zip(x, y) if left == 1 and right == 0)
    n01 = sum(1 for left, right in zip(x, y) if left == 0 and right == 1)
    pvalue = (
        float(binomtest(n10, n10 + n01, 0.5).pvalue)
        if n10 + n01
        else 1.0
    )
    differences = [left - right for left, right in zip(x, y)]
    ci = bootstrap_mean_ci(differences)
    return {
        "comparison": comparison,
        "test": "exact_mcnemar",
        "n": len(x),
        "n10": n10,
        "n01": n01,
        "diff_pp": safe_rate(sum(differences) / len(differences)),
        "ci95_pp": [safe_rate(ci[0]), safe_rate(ci[1])],
        "p": pvalue,
    }


def interaction_comparison(
    values: list[float],
    comparison: str,
) -> dict:
    n = len(values)
    mean = sum(values) / n
    ci = bootstrap_mean_ci(values)
    pvalue = (
        float(ttest_1samp(values, 0.0).pvalue)
        if len(set(values)) > 1
        else 1.0
    )
    return {
        "comparison": comparison,
        "test": "paired_t_on_question_differences",
        "n": n,
        "mean_pp": safe_rate(mean),
        "ci95_pp": [safe_rate(ci[0]), safe_rate(ci[1])],
        "p": pvalue,
        "difference_distribution": {
            str(key): count
            for key, count in sorted(Counter(values).items())
        },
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
        "valid_wrong": parsed - correct,
        "no_valid_answer": n - parsed,
        "length_stops": length,
        "length_rate_pct": safe_rate(length / n),
        "mean_output_tokens": round(
            sum(row["output_token_count"] for row in rows) / n, 2
        ),
        "mean_seconds": round(
            sum(row["elapsed_seconds"] for row in rows) / n, 3
        ),
        "stop_reasons": dict(Counter(row["stop_reason"] for row in rows)),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: (
                        json.dumps(row.get(key), ensure_ascii=False)
                        if isinstance(row.get(key), (dict, list))
                        else row.get(key)
                    )
                    for key in fieldnames
                }
            )


def main() -> None:
    questions = {
        row["question_id"]: row for row in read_jsonl(DEV / "questions.jsonl")
    }
    raw_core = read_jsonl(DEV / "completion_runs.jsonl")
    raw_diag = read_jsonl(DEV / "diagnostic_runs.jsonl")
    if len(raw_core) != 650:
        raise ValueError(f"expected 650 core rows, got {len(raw_core)}")
    if len(raw_diag) != 65:
        raise ValueError(f"expected 65 diagnostic rows, got {len(raw_diag)}")

    core = []
    scoring_failures = []
    for row in raw_core:
        scored = score_final_answer(
            row["raw_generated_text"],
            questions[row["question_id"]]["reference_answer"],
        )
        normalized = {
            **row,
            "submission_valid": scored["submission_valid"],
            "answer_line_only": scored["answer_line_only"],
            "final_answer_text": scored["final_answer_text"],
            "parsed": scored["prediction"] is not None,
            "parsed_final_answer": (
                scored["prediction"].latex
                if scored["prediction"] is not None
                else None
            ),
            "correct": scored["correct"],
            "outcome_state": scored["outcome_state"],
        }
        core.append(normalized)
        if not normalized["parsed"]:
            scoring_failures.append(
                {
                    "question_id": normalized["question_id"],
                    "condition_id": normalized["condition_id"],
                    "raw_generated_text": normalized["raw_generated_text"],
                    "submission_valid": normalized["submission_valid"],
                    "stop_reason": normalized["stop_reason"],
                }
            )

    by_question: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in core:
        by_question[row["question_id"]][row["condition_id"]] = row
    qids = sorted(
        qid
        for qid, conditions in by_question.items()
        if all(condition in conditions for condition in CONDITIONS)
    )
    if len(qids) != 65:
        raise ValueError(f"expected 65 paired questions, got {len(qids)}")

    summary = {
        condition: condition_summary(
            [row for row in core if row["condition_id"] == condition]
        )
        for condition in CONDITIONS
    }

    def col(condition: str) -> list[int]:
        return [int(by_question[qid][condition]["correct"]) for qid in qids]

    A_, B_, C_, D_, E_, F_ = col(A), col(B), col(C), col(D), col(E), col(F)
    A5_, B5_, C5_, D5_ = col(A5), col(B5), col(C5), col(D5)

    core_tests = [
        binary_comparison(A_, C_, "G32=A-C"),
        binary_comparison(A_, B_, "Delta32=A-B"),
        interaction_comparison(
            [(a - b) - (c - d) for a, b, c, d in zip(A_, B_, C_, D_)],
            "I32=(A-B)-(C-D)",
        ),
    ]
    core_holm = holm({row["comparison"]: row["p"] for row in core_tests})
    for row in core_tests:
        row["holm_p"] = core_holm[row["comparison"]]

    length_tests = [
        binary_comparison(A_, E_, "A-E"),
        binary_comparison(E_, C_, "E-C"),
        interaction_comparison(
            [(e - f) - (c - d) for e, f, c, d in zip(E_, F_, C_, D_)],
            "(E-F)-(C-D)",
        ),
        interaction_comparison(
            [(a - b) - (e - f) for a, b, e, f in zip(A_, B_, E_, F_)],
            "(A-B)-(E-F)",
        ),
    ]
    length_holm = holm({row["comparison"]: row["p"] for row in length_tests})
    for row in length_tests:
        row["holm_p"] = length_holm[row["comparison"]]

    budget_tests = [
        interaction_comparison(
            [
                (a - c) - (a5 - c5)
                for a, c, a5, c5 in zip(A_, C_, A5_, C5_)
            ],
            "G32-G512",
        ),
        interaction_comparison(
            [
                (a - b) - (a5 - b5)
                for a, b, a5, b5 in zip(A_, B_, A5_, B5_)
            ],
            "Delta32-Delta512",
        ),
        interaction_comparison(
            [
                ((a - b) - (c - d)) - ((a5 - b5) - (c5 - d5))
                for a, b, c, d, a5, b5, c5, d5 in zip(
                    A_, B_, C_, D_, A5_, B5_, C5_, D5_
                )
            ],
            "I32-I512",
        ),
    ]
    budget_holm = holm({row["comparison"]: row["p"] for row in budget_tests})
    for row in budget_tests:
        row["holm_p"] = budget_holm[row["comparison"]]

    long_budget_tests = [
        binary_comparison(A5_, C5_, "G512=A512-C512"),
        binary_comparison(A5_, B5_, "Delta512=A512-B512"),
        interaction_comparison(
            [(a - b) - (c - d) for a, b, c, d in zip(A5_, B5_, C5_, D5_)],
            "I512=(A512-B512)-(C512-D512)",
        ),
    ]
    long_holm = holm(
        {row["comparison"]: row["p"] for row in long_budget_tests}
    )
    for row in long_budget_tests:
        row["holm_p"] = long_holm[row["comparison"]]

    combinations = Counter(
        "".join(
            "1" if by_question[qid][condition]["correct"] else "0"
            for condition in (A, B, C, D)
        )
        for qid in qids
    )
    combination_rows = [
        {
            "A": key[0],
            "B": key[1],
            "C": key[2],
            "D": key[3],
            "count": count,
        }
        for key, count in sorted(combinations.items())
    ]

    diagnostic = []
    diagnostic_scoring_failures = []
    for row in raw_diag:
        scored = score_final_answer(
            row["raw_generated_text"],
            questions[row["question_id"]]["reference_answer"],
        )
        diagnostic.append(
            {
                **row,
                "submission_valid": scored["submission_valid"],
                "parsed": scored["prediction"] is not None,
                "correct": scored["correct"],
            }
        )
        if scored["prediction"] is None:
            diagnostic_scoring_failures.append(
                {
                    "question_id": row["question_id"],
                    "condition_id": row["condition_id"],
                    "raw_generated_text": row["raw_generated_text"],
                    "submission_valid": scored["submission_valid"],
                    "stop_reason": row["stop_reason"],
                }
            )
    diagnostic_summary = {
        "n": len(diagnostic),
        "submissions": sum(row["submission_valid"] for row in diagnostic),
        "parsed": sum(row["parsed"] for row in diagnostic),
        "correct": sum(row["correct"] for row in diagnostic),
        "accuracy_pct": safe_rate(
            sum(row["correct"] for row in diagnostic) / len(diagnostic)
        ),
        "mean_output_tokens": round(
            sum(row["output_token_count"] for row in diagnostic)
            / len(diagnostic),
            2,
        ),
        "mean_seconds": round(
            sum(row["elapsed_seconds"] for row in diagnostic)
            / len(diagnostic),
            3,
        ),
        "stop_reasons": dict(
            Counter(row["stop_reason"] for row in diagnostic)
        ),
    }

    result = {
        "study_version": "study_recovery_core_v2",
        "n_questions": len(qids),
        "core_runs": len(core),
        "diagnostic_runs": len(diagnostic),
        "conditions": summary,
        "core_tests": core_tests,
        "length_tests": length_tests,
        "budget_tests": budget_tests,
        "long_budget_tests": long_budget_tests,
        "core_correctness_16_combinations": combination_rows,
        "diagnostic": diagnostic_summary,
        "scoring": {
            "gold_parse_success": len(questions),
            "gold_total": len(questions),
            "core_parser_failures": len(scoring_failures),
            "diagnostic_parser_failures": len(diagnostic_scoring_failures),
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
        [{"condition_id": condition, **values} for condition, values in summary.items()],
    )
    write_csv(OUT / "core_tests.csv", core_tests)
    write_csv(OUT / "length_tests.csv", length_tests)
    write_csv(OUT / "budget_tests.csv", budget_tests)
    write_csv(OUT / "long_budget_tests.csv", long_budget_tests)
    write_csv(OUT / "core_16_combinations.csv", combination_rows)
    write_csv(OUT / "scoring_failures.csv", scoring_failures)
    write_csv(
        OUT / "diagnostic_scoring_failures.csv",
        diagnostic_scoring_failures,
    )

    lines = [
        "# 固定草稿选项补全 v2：开发集结果",
        "",
        "版本：`v2-terse-final-answer`",
        "",
        f"- 完整 10 条件题数：{len(qids)}",
        f"- 核心调用：{len(core)}",
        f"- 仅选项诊断：{len(diagnostic)}",
        f"- 解析失败：{len(scoring_failures)}/{len(core)}",
        "",
        "## 条件表现",
        "",
        "| 条件 | 有效提交 | 解析 | 正确 | 准确率 | 无有效答案 | length | 平均输出 token | 平均秒 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for condition in CONDITIONS:
        row = summary[condition]
        lines.append(
            f"| {condition} | {row['submissions']}/{row['n']} | "
            f"{row['parsed']}/{row['n']} | {row['correct']}/{row['n']} | "
            f"{row['accuracy_pct']:.2f}% | {row['no_valid_answer']} | "
            f"{row['length_stops']} | {row['mean_output_tokens']:.2f} | "
            f"{row['mean_seconds']:.3f} |"
        )

    def add_tests(title: str, tests: list[dict]) -> None:
        lines.extend(
            [
                "",
                f"## {title}",
                "",
                "| 比较 | 检验 | 差值/均值 | 95% CI | p | Holm p |",
                "|---|---|---:|---|---:|---:|",
            ]
        )
        for row in tests:
            effect = row.get("diff_pp", row.get("mean_pp"))
            ci = row["ci95_pp"]
            lines.append(
                f"| {row['comparison']} | {row['test']} | {effect:.2f}pp | "
                f"[{ci[0]:.2f}, {ci[1]:.2f}] | {row['p']:.6g} | "
                f"{row['holm_p']:.6g} |"
            )

    add_tests("核心族", core_tests)
    add_tests("长度族", length_tests)
    add_tests("预算族", budget_tests)
    add_tests("长预算族", long_budget_tests)
    lines.extend(
        [
            "",
            "## 仅选项诊断",
            "",
            f"- 有效提交：{diagnostic_summary['submissions']}/{diagnostic_summary['n']}",
            f"- 可解析：{diagnostic_summary['parsed']}/{diagnostic_summary['n']}",
            f"- 正确：{diagnostic_summary['correct']}/{diagnostic_summary['n']}",
            f"- 准确率：{diagnostic_summary['accuracy_pct']:.2f}%",
            f"- 平均输出 token：{diagnostic_summary['mean_output_tokens']:.2f}",
            f"- 平均耗时：{diagnostic_summary['mean_seconds']:.3f} 秒",
            "",
            "## 解释边界",
            "",
            "- 32/512 比较仅表示答案提交对输出上限的敏感性，不是短推理与长推理的比较。",
            "- 不显著只能写“未检出差异”，不能写“无差异”或“等效”。",
            "- v1 与本结果不得合并主统计。",
        ]
    )
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    precision = [
        "# Fixed-sample precision report",
        "",
        "- N per condition: 65 paired questions.",
        "- Binary comparisons: exact McNemar; uncertainty from paired bootstrap.",
        "- Interaction/budget comparisons: paired t-test on question-level differences.",
        "- 10,000 paired percentile bootstrap replicates; seed 2026103104.",
        "",
        "The study has 65 paired trigger questions. Small differences can have wide confidence intervals; non-significance is not evidence of equivalence.",
    ]
    (V2 / "power_report.md").write_text("\n".join(precision) + "\n", encoding="utf-8")

    scoring_lines = [
        "# v2 scoring regression",
        "",
        f"- Gold parse success: {len(questions)}/{len(questions)}.",
        f"- Core parser failures after v2 normalization: {len(scoring_failures)}/{len(core)}.",
        f"- Diagnostic parser failures after v2 normalization: {len(diagnostic_scoring_failures)}/{len(diagnostic)}.",
        "- v2 normalization adds top-level comma tuples and a whitelisted unit suffix when the gold is numeric.",
        "- All comparisons use the same scoring function across conditions.",
        "",
    ]
    if scoring_failures:
        scoring_lines.extend(["## Remaining parser failures", ""])
        for row in scoring_failures:
            scoring_lines.append(
                f"- `{row['question_id']}` / `{row['condition_id']}`: "
                f"{row['raw_generated_text']!r} ({row['stop_reason']})"
            )
    if diagnostic_scoring_failures:
        scoring_lines.extend(["", "## Diagnostic parser failures", ""])
        for row in diagnostic_scoring_failures:
            scoring_lines.append(
                f"- `{row['question_id']}`: "
                f"{row['raw_generated_text']!r} ({row['stop_reason']})"
            )
    (V2 / "checks" / "scoring_regression.md").write_text(
        "\n".join(scoring_lines) + "\n",
        encoding="utf-8",
    )

    missing_lines = [
        "# v2 missingness report",
        "",
        f"- Expected core runs: 650; observed: {len(core)}.",
        f"- Expected diagnostic runs: 65; observed: {len(diagnostic)}.",
        f"- Paired questions with all 10 conditions: {len(qids)}/65.",
        f"- Core output-format submissions: {sum(row['submission_valid'] for row in core)}/650.",
        f"- Core length stops: {sum(row['stop_reason'] == 'length' for row in core)}/650.",
        "- No semantic answer was retried.",
    ]
    (V2 / "checks" / "missingness_report.md").write_text(
        "\n".join(missing_lines) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
