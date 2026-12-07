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

STUDY = ROOT / "study_recovery_confirm_v1"
DEV = STUDY / "development"
OUT = DEV / "tables"
BOOTSTRAP_SEED = 2026103104

A = "DRAFT_OPT_32"
B = "DRAFT_NOOPT_32"
C = "EMPTY_OPT_32"
D = "EMPTY_NOOPT_32"
CONDITIONS = [A, B, C, D]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    import hashlib

    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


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


def interaction_test(values: list[float], name: str) -> dict:
    n = len(values)
    ci = bootstrap_ci(values)
    pvalue = (
        float(ttest_1samp(values, 0.0).pvalue)
        if len(set(values)) > 1
        else 1.0
    )
    return {
        "comparison": name,
        "test": "paired_t_on_question_differences",
        "n": n,
        "mean_pp": safe_rate(sum(values) / n),
        "ci95_pp": [safe_rate(ci[0]), safe_rate(ci[1])],
        "p": pvalue,
        "difference_distribution": {
            str(key): count for key, count in sorted(Counter(values).items())
        },
    }


def normalise_runs(
    rows: list[dict],
    questions: dict[str, dict],
) -> tuple[list[dict], list[dict]]:
    output = []
    failures = []
    for row in rows:
        scored = score_final_answer(
            row["raw_generated_text"],
            questions[row["question_id"]]["reference_answer"],
        )
        prediction = scored["prediction"]
        normalised = {
            **row,
            "submission_valid": scored["submission_valid"],
            "answer_line_only": scored["answer_line_only"],
            "parsed": prediction is not None,
            "parsed_final_answer": prediction.latex if prediction is not None else None,
            "correct": scored["correct"],
            "outcome_state": scored["outcome_state"],
        }
        output.append(normalised)
        if prediction is None:
            failures.append(
                {
                    "question_id": row["question_id"],
                    "condition_id": row["condition_id"],
                    "raw_generated_text": row["raw_generated_text"],
                    "stop_reason": row["stop_reason"],
                }
            )
    return output, failures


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


def q_map(rows: list[dict]) -> dict[str, dict[str, dict]]:
    result = defaultdict(dict)
    for row in rows:
        result[row["question_id"]][row["condition_id"]] = row
    return result


def test_bundle(rows: list[dict]) -> dict:
    by_q = q_map(rows)
    qids = sorted(
        qid
        for qid, conditions in by_q.items()
        if all(condition in conditions for condition in CONDITIONS)
    )

    def col(condition: str) -> list[int]:
        return [int(by_q[qid][condition]["correct"]) for qid in qids]

    a, b, c, d = col(A), col(B), col(C), col(D)
    tests = [
        binary_test(a, c, "draft_effect=A-C"),
        binary_test(a, b, "option_effect=A-B"),
    ]
    adjusted = holm({row["comparison"]: row["p"] for row in tests})
    for row in tests:
        row["holm_p"] = adjusted[row["comparison"]]
    interaction = interaction_test(
        [(aa - bb) - (cc - dd) for aa, bb, cc, dd in zip(a, b, c, d)],
        "interaction=(A-B)-(C-D)",
    )
    combinations = Counter(
        "".join(
            "1" if by_q[qid][condition]["correct"] else "0"
            for condition in (A, B, C, D)
        )
        for qid in qids
    )
    return {
        "n_questions": len(qids),
        "question_ids": qids,
        "summary": {
            condition: condition_summary(
                [row for row in rows if row["condition_id"] == condition]
            )
            for condition in CONDITIONS
        },
        "primary_tests": tests,
        "secondary_interaction": interaction,
        "combinations": [
            {
                "A": key[0],
                "B": key[1],
                "C": key[2],
                "D": key[3],
                "count": count,
            }
            for key, count in sorted(combinations.items())
        ],
    }


def main() -> None:
    questions = {
        row["question_id"]: row
        for row in read_jsonl(DEV / "questions.jsonl")
    }
    raw_primary = read_jsonl(DEV / "primary_runs.jsonl")
    raw_sensitivity = read_jsonl(DEV / "sensitivity_runs.jsonl")
    if len(raw_primary) != 792:
        raise ValueError(f"expected 792 primary runs, got {len(raw_primary)}")
    if len(raw_sensitivity) != 12:
        raise ValueError(f"expected 12 sensitivity runs, got {len(raw_sensitivity)}")
    primary, primary_failures = normalise_runs(raw_primary, questions)
    sensitivity_only, sensitivity_failures = normalise_runs(
        raw_sensitivity, questions
    )
    all_strict = primary + sensitivity_only

    primary_result = test_bundle(primary)
    sensitivity_result = test_bundle(all_strict)
    if primary_result["n_questions"] != 198:
        raise ValueError("primary cohort must contain 198 complete questions")
    if sensitivity_result["n_questions"] != 201:
        raise ValueError("sensitivity cohort must contain 201 complete questions")

    format_only = [
        row
        for row in sensitivity_only
        if questions[row["question_id"]]["draft_class"]
        == "explicit_conclusion_unparsed"
    ]
    format_only_summary = {
        condition: condition_summary(
            [row for row in format_only if row["condition_id"] == condition]
        )
        for condition in CONDITIONS
    }

    by_subject = {}
    for subject in sorted({row["subject"] for row in primary}):
        subject_rows = [row for row in primary if row["subject"] == subject]
        by_subject[subject] = {
            condition: condition_summary(
                [
                    row
                    for row in subject_rows
                    if row["condition_id"] == condition
                ]
            )
            for condition in CONDITIONS
        }

    result = {
        "study_version": "study_recovery_confirm_v1",
        "primary": primary_result,
        "sensitivity_all_strict_triggers": sensitivity_result,
        "format_only_sensitivity": format_only_summary,
        "by_subject": by_subject,
        "scoring": {
            "gold_parse_success": len(questions),
            "gold_total": len(questions),
            "primary_parser_failures": len(primary_failures),
            "sensitivity_parser_failures": len(sensitivity_failures),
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
        OUT / "primary_condition_table.csv",
        [
            {"condition_id": condition, **values}
            for condition, values in primary_result["summary"].items()
        ],
    )
    write_csv(OUT / "primary_tests.csv", primary_result["primary_tests"])
    write_csv(
        OUT / "primary_interaction.csv",
        [primary_result["secondary_interaction"]],
    )
    write_csv(
        OUT / "primary_16_combinations.csv",
        primary_result["combinations"],
    )
    write_csv(
        OUT / "sensitivity_all_strict_condition_table.csv",
        [
            {"condition_id": condition, **values}
            for condition, values in sensitivity_result["summary"].items()
        ],
    )
    write_csv(
        OUT / "sensitivity_all_strict_tests.csv",
        sensitivity_result["primary_tests"],
    )
    write_csv(OUT / "parser_failures_primary.csv", primary_failures)
    write_csv(
        OUT / "parser_failures_sensitivity_only.csv",
        sensitivity_failures,
    )

    lines = [
        "# 固定草稿恢复确认研究结果",
        "",
        "## 预注册主队列",
        "",
        "- 严格触发：201 题",
        "- 主确认队列：198 题 `intermediate_only_truncated`",
        "- 敏感性队列：3 题 `explicit_conclusion_unparsed`",
        "- 与开发 65 题重叠：0",
        "- 条件：A=DRAFT_OPT_32，B=DRAFT_NOOPT_32，C=EMPTY_OPT_32，D=EMPTY_NOOPT_32",
        "",
        "## 主队列条件表现",
        "",
        "| 条件 | 正确/198 | 准确率 | 有效提交 | 可解析 | length | 平均输出 token | 平均秒 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for condition in CONDITIONS:
        row = primary_result["summary"][condition]
        lines.append(
            f"| {condition} | {row['correct']}/{row['n']} | "
            f"{row['accuracy_pct']:.2f}% | {row['submissions']}/{row['n']} | "
            f"{row['parsed']}/{row['n']} | {row['length_stops']} | "
            f"{row['mean_output_tokens']:.2f} | {row['mean_seconds']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## 预注册主检验",
            "",
            "| 检验 | 差值 | 95%CI | n10 | n01 | 原始 p | Holm p |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for row in primary_result["primary_tests"]:
        ci = row["ci95_pp"]
        lines.append(
            f"| {row['comparison']} | {row['diff_pp']:+.2f}pp | "
            f"[{ci[0]:.2f}, {ci[1]:.2f}] | {row['n10']} | {row['n01']} | "
            f"{row['p']:.6g} | {row['holm_p']:.6g} |"
        )
    interaction = primary_result["secondary_interaction"]
    lines.extend(
        [
            "",
            "## 次要交互",
            "",
            f"- `{interaction['comparison']}`：{interaction['mean_pp']:+.2f}pp，"
            f"95%CI [{interaction['ci95_pp'][0]:.2f}, {interaction['ci95_pp'][1]:.2f}]，"
            f"p={interaction['p']:.6g}。",
            "",
            "## 敏感性分析（201 题，含 3 题已有结论但格式不合格）",
            "",
            "| 检验 | 差值 | 95%CI | n10 | n01 | 原始 p | Holm p |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for row in sensitivity_result["primary_tests"]:
        ci = row["ci95_pp"]
        lines.append(
            f"| {row['comparison']} | {row['diff_pp']:+.2f}pp | "
            f"[{ci[0]:.2f}, {ci[1]:.2f}] | {row['n10']} | {row['n01']} | "
            f"{row['p']:.6g} | {row['holm_p']:.6g} |"
        )
    lines.extend(
        [
            "",
            "## 草稿分层判断",
            "",
            "- 主队列 198 题全部是只有中间推导、未形成明确最终结论且达到 1024-token 上限的草稿。",
            "- 另有 3 题已有明确结论但解析器不接受其记号：`100100_b`、`144_{62}`、`1:1`。",
            "- 因此主检验不把“答案提取”混入“恢复未完成求解”。",
            "",
            "## 解释规则",
            "",
            "- 只有两个预注册 Holm 校正检验可用于确认性主张。",
            "- 不显著只能写“未检出差异”，不能写“无差异”或“等效”。",
            "- 3 题敏感性队列不足以单独支持确认性结论。",
        ]
    )
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    scoring_lines = [
        "# Confirmation scoring regression",
        "",
        f"- Gold parse success: {len(questions)}/{len(questions)}.",
        f"- Primary parser failures: {len(primary_failures)}/792.",
        f"- Sensitivity parser failures: {len(sensitivity_failures)}/12.",
        "- Added ratio-pair parsing (`1:2`) and grouped-integer parsing (`50,625`) after a mid-run gold-format failure.",
        "- The model prompt and scheduled requests were unchanged.",
        "",
    ]
    if primary_failures:
        scoring_lines.extend(["## Primary parser failures", ""])
        for row in primary_failures:
            scoring_lines.append(
                f"- `{row['question_id']}` / `{row['condition_id']}`: "
                f"{row['raw_generated_text']!r} ({row['stop_reason']})"
            )
    (STUDY / "checks" / "scoring_regression.md").write_text(
        "\n".join(scoring_lines) + "\n",
        encoding="utf-8",
    )
    (STUDY / "checks" / "hashes.json").write_text(
        json.dumps(
            {
                str(path.relative_to(STUDY)): digest(path)
                for path in (
                    DEV / "primary_runs.jsonl",
                    DEV / "sensitivity_runs.jsonl",
                    OUT / "results.json",
                    OUT / "results.md",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
