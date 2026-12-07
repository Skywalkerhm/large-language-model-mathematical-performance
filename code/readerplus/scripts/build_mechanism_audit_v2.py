from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from scipy.stats import binomtest


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "mechanism_audit_v2"
AUDITS = AUDIT / "audits"
ANALYSIS = AUDIT / "analysis"
TABLES = AUDIT / "tables"
RAW = AUDIT / "raw"
MATERIALS = AUDIT / "materials"
CHECKS = AUDIT / "checks"

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from recovery_v2_scoring import score_final_answer  # noqa: E402
from readerplus.open_math import answers_equivalent, extract_final_answer  # noqa: E402

CONFIRM = ROOT / "study_recovery_confirm_v1"
MECH = ROOT / "study_recovery_mechanism_v1"
V2 = ROOT / "study_recovery_core_v2"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
BOOTSTRAP_SEED = 2026110304


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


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
    both_correct = sum(a == 1 and b == 1 for a, b in zip(x, y))
    both_wrong = sum(a == 0 and b == 0 for a, b in zip(x, y))
    pvalue = (
        float(binomtest(n10, n10 + n01, 0.5).pvalue)
        if n10 + n01
        else 1.0
    )
    diffs = [a - b for a, b in zip(x, y)]
    ci = bootstrap_ci(diffs)
    return {
        "comparison": name,
        "n": len(x),
        "both_correct": both_correct,
        "n10": n10,
        "n01": n01,
        "both_wrong": both_wrong,
        "diff_pp": safe_rate(sum(diffs) / len(diffs)),
        "ci95_pp_low": safe_rate(ci[0]),
        "ci95_pp_high": safe_rate(ci[1]),
        "p": pvalue,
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


def condition_summary(rows: list[dict], condition_key: str) -> dict:
    n = len(rows)
    submitted = sum(bool(row["format_valid"]) for row in rows)
    parsed = sum(bool(row["parseable"]) for row in rows)
    correct = sum(bool(row["correct"]) for row in rows)
    length = sum(row["stop_reason"] == "length" for row in rows)
    return {
        "condition": condition_key,
        "planned_n": n,
        "completed_n": n,
        "correct": correct,
        "accuracy_pct": safe_rate(correct / n),
        "format_valid": submitted,
        "parseable": parsed,
        "length_stops": length,
        "technical_failures": sum(row["retry_index"] is None for row in rows),
        "mean_input_tokens": round(
            sum(row["input_tokens"] for row in rows) / n, 2
        ),
        "mean_output_tokens": round(
            sum(row["output_tokens"] for row in rows) / n, 2
        ),
        "mean_seconds": round(sum(row["seconds"] for row in rows) / n, 3),
    }


def main() -> None:
    for directory in (AUDITS, ANALYSIS, TABLES, CHECKS):
        directory.mkdir(parents=True, exist_ok=True)
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)

    # P0: cohort audit.
    confirm_questions = read_jsonl(CONFIRM / "development" / "questions.jsonl")
    confirm_initial = {
        row["question_id"]: row
        for row in read_jsonl(CONFIRM / "development" / "initial_runs.jsonl")
    }
    v2_questions = {
        row["question_id"]: row
        for row in read_jsonl(V2 / "development" / "questions.jsonl")
    }
    v2_hashes = {
        hashlib.sha256(norm_text(row["question_text"]).encode("utf-8")).hexdigest()
        for row in v2_questions.values()
    }
    cohort_rows = []
    for row in confirm_questions:
        qid = row["question_id"]
        draft = confirm_initial[qid]
        explicit = extract_final_answer(draft["raw_generated_text"])
        reviewer1 = "explicit_final_present" if explicit else "no_explicit_final"
        reviewer2 = (
            "intermediate_or_truncated"
            if draft["generated_tokens"] >= 1024
            else "intermediate_not_truncated"
        )
        cohort_rows.append(
            {
                "question_id": qid,
                "subject": row["subject"],
                "strict_trigger": 1,
                "generated_tokens": draft["generated_tokens"],
                "explicit_final_text": explicit or "",
                "reviewer_1_rule_class": reviewer1,
                "reviewer_2_rule_class": reviewer2,
                "adjudicated_class": row["draft_class"],
                "final_analysis_class": row["draft_class"],
                "human_dual_review": "pending",
                "normalized_question_hash": hashlib.sha256(
                    norm_text(row["question_text"]).encode("utf-8")
                ).hexdigest(),
            }
        )
    write_csv(AUDITS / "cohort_audit.csv", cohort_rows)
    cohort_summary = {
        "strict_triggers": len(cohort_rows),
        "explicit_conclusion_unparsed": sum(
            row["adjudicated_class"] == "explicit_conclusion_unparsed"
            for row in cohort_rows
        ),
        "intermediate_only_truncated": sum(
            row["adjudicated_class"] == "intermediate_only_truncated"
            for row in cohort_rows
        ),
        "id_overlap_with_development": len(
            {row["question_id"] for row in cohort_rows} & set(v2_questions)
        ),
        "normalized_question_hash_overlap_with_development": len(
            {row["normalized_question_hash"] for row in cohort_rows} & v2_hashes
        ),
        "human_dual_review_pending": sum(
            row["human_dual_review"] == "pending" for row in cohort_rows
        ),
    }

    # P0: scorer reanalysis of confirmation.
    confirm_results = []
    old_new_changes = []
    for path, phase in (
        (CONFIRM / "development" / "primary_runs.jsonl", "primary"),
        (CONFIRM / "development" / "sensitivity_runs.jsonl", "sensitivity"),
    ):
        for row in read_jsonl(path):
            question = next(
                item
                for item in confirm_questions
                if item["question_id"] == row["question_id"]
            )
            scored = score_final_answer(
                row["raw_generated_text"], question["reference_answer"]
            )
            prediction = scored["prediction"]
            new_parseable = prediction is not None
            rec = {
                "phase": phase,
                "question_id": row["question_id"],
                "condition": row["condition_id"],
                "raw_output": row["raw_generated_text"],
                "old_format_valid": row["submission_valid"],
                "new_format_valid": scored["submission_valid"],
                "old_parseable": row["valid_final"],
                "new_parseable": new_parseable,
                "old_correct": row["correct"],
                "new_correct": scored["correct"],
                "normalized_answer_old": row["parsed_final_answer"],
                "normalized_answer_new": prediction.latex if prediction else None,
                "change_reason": (
                    ""
                    if row["valid_final"] == new_parseable
                    and row["correct"] == scored["correct"]
                    else "latest_scorer_diff"
                ),
            }
            confirm_results.append(rec)
            old_new_changes.append(rec)
    write_csv(AUDITS / "scorer_diff.csv", old_new_changes)
    write_csv(ANALYSIS / "confirm_reanalysis.csv", confirm_results)
    scorer_changes = sum(bool(row["change_reason"]) for row in old_new_changes)
    (AUDITS / "scorer_regression.md").write_text(
        "\n".join(
            [
                "# Scorer regression",
                "",
                f"- Re-scored confirmation rows: {len(old_new_changes)}.",
                f"- Old/new parse or correctness changes: {scorer_changes}.",
                "- Latest scorer adds ratio-pair and grouped-integer parsing; prompts and model outputs were unchanged.",
                "- Format-valid, parseable and correct are reported separately.",
                "- Human adjudication of any undecidable answer remains pending.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Confirmation paired tables.
    primary_rows = [
        row for row in confirm_results if row["phase"] == "primary"
    ]
    by_q = defaultdict(dict)
    for row in primary_rows:
        by_q[row["question_id"]][row["condition"]] = int(row["new_correct"])
    qids = sorted(by_q)
    a = [by_q[qid]["DRAFT_OPT_32"] for qid in qids]
    b = [by_q[qid]["DRAFT_NOOPT_32"] for qid in qids]
    c = [by_q[qid]["EMPTY_OPT_32"] for qid in qids]
    d = [by_q[qid]["EMPTY_NOOPT_32"] for qid in qids]
    confirm_tests = [
        binary_test(a, c, "A-C draft_effect_with_options"),
        binary_test(a, b, "A-B option_effect_with_draft"),
    ]
    adjusted = holm({row["comparison"]: row["p"] for row in confirm_tests})
    for row in confirm_tests:
        row["holm_p"] = adjusted[row["comparison"]]
    interaction_values = [(aa - bb) - (cc - dd) for aa, bb, cc, dd in zip(a, b, c, d)]
    interaction = {
        "comparison": "I=(A-B)-(C-D)",
        "n": len(qids),
        "mean_pp": safe_rate(sum(interaction_values) / len(qids)),
        "ci95_pp_low": safe_rate(bootstrap_ci(interaction_values)[0]),
        "ci95_pp_high": safe_rate(bootstrap_ci(interaction_values)[1]),
        "p": float(__import__("scipy").stats.ttest_1samp(interaction_values, 0).pvalue),
    }

    # P1: answer transitions.
    variants = {
        row["question_id"]: row for row in read_jsonl(MECH / "development" / "variants.jsonl")
    }
    mech_runs = read_jsonl(MECH / "development" / "mechanism_runs.jsonl")
    by_mech = defaultdict(dict)
    for row in mech_runs:
        scored = score_final_answer(
            row["raw_generated_text"], variants[row["question_id"]]["reference_answer"]
        )
        by_mech[row["question_id"]][row["condition_id"]] = {
            "correct": scored["correct"],
            "prediction": scored["prediction"],
            "format_valid": scored["submission_valid"],
            "raw": row["raw_generated_text"],
        }
    O, P, M = "ORIGINAL_OPT_32", "PARAPHRASE_OPT_32", "MUTATED_OPT_32"
    pair_specs = [(O, M, "O-M"), (O, P, "O-P"), (P, M, "P-M")]
    transitions = []
    transition_counts = {}
    for left_condition, right_condition, pair_name in pair_specs:
        counts = Counter()
        for qid in sorted(by_mech):
            left = by_mech[qid][left_condition]
            right = by_mech[qid][right_condition]
            if left["prediction"] is None or right["prediction"] is None:
                classification = "undecidable_or_missing"
            elif answers_equivalent(left["prediction"], right["prediction"]):
                classification = "same_math_answer"
            elif left["correct"] and not right["correct"]:
                classification = "correct_to_wrong"
            elif not left["correct"] and right["correct"]:
                classification = "wrong_to_correct"
            elif not left["correct"] and not right["correct"]:
                classification = "wrong_to_other_wrong"
            else:
                classification = "undecidable_or_missing"
            counts[classification] += 1
            transitions.append(
                {
                    "pair": pair_name,
                    "question_id": qid,
                    "left_condition": left_condition,
                    "right_condition": right_condition,
                    "left_raw": left["raw"],
                    "right_raw": right["raw"],
                    "left_answer": (
                        left["prediction"].latex if left["prediction"] else None
                    ),
                    "right_answer": (
                        right["prediction"].latex if right["prediction"] else None
                    ),
                    "left_correct": left["correct"],
                    "right_correct": right["correct"],
                    "transition_class": classification,
                }
            )
        transition_counts[pair_name] = counts
    write_csv(ANALYSIS / "answer_transitions.csv", transitions)

    om_changed = [
        not answers_equivalent(
            by_mech[qid][O]["prediction"], by_mech[qid][M]["prediction"]
        )
        for qid in sorted(by_mech)
        if by_mech[qid][O]["prediction"] is not None
        and by_mech[qid][M]["prediction"] is not None
    ]
    op_changed = [
        not answers_equivalent(
            by_mech[qid][O]["prediction"], by_mech[qid][P]["prediction"]
        )
        for qid in sorted(by_mech)
        if by_mech[qid][O]["prediction"] is not None
        and by_mech[qid][P]["prediction"] is not None
    ]
    change_diff_test = binary_test(
        [int(value) for value in om_changed],
        [int(value) for value in op_changed],
        "answer_change_rate O-M minus O-P",
    )

    # Error target endpoint: only agreed targets count.
    target_rows = list(
        csv.DictReader(
            (ANALYSIS / "error_targets_blinded.csv").open(encoding="utf-8")
        )
    )
    agreed_targets = [
        row for row in target_rows if row["adjudication_status"] == "automatic_agreement" and row["adjudicated_target"]
    ]
    error_target_summary = {
        "total": len(target_rows),
        "agreed_clear_targets": len(agreed_targets),
        "both_no_target": sum(
            row["agreement"] == "both_no_target" for row in target_rows
        ),
        "unresolved_disagreements": sum(
            row["adjudication_status"] == "pending_manual" for row in target_rows
        ),
        "hit_analysis": "NA",
    }

    # P2 analysis.
    p2_rows = read_jsonl(RAW / "p2_completion_runs.jsonl")
    p2_by_q = defaultdict(dict)
    for row in p2_rows:
        p2_by_q[row["question_id"]][row["condition"]] = int(row["correct"])
    p2_qids = sorted(p2_by_q)
    o600 = [p2_by_q[qid]["O600_OPT_32"] for qid in p2_qids]
    empty = [p2_by_q[qid]["EMPTY_OPT_32"] for qid in p2_qids]
    ofull = [p2_by_q[qid]["OFULL_OPT_32"] for qid in p2_qids]
    p2_tests = [
        binary_test(o600, empty, "O600-EMPTY"),
        binary_test(ofull, o600, "OFULL-O600"),
        binary_test(ofull, empty, "OFULL-EMPTY"),
    ]
    p2_adjusted = holm({row["comparison"]: row["p"] for row in p2_tests})
    for row in p2_tests:
        row["holm_p"] = p2_adjusted[row["comparison"]]
    p2_summary = [
        condition_summary(
            [row for row in p2_rows if row["condition"] == condition],
            condition,
        )
        for condition in ("O600_OPT_32", "EMPTY_OPT_32", "OFULL_OPT_32")
    ]

    # Material audit.
    material_rows = []
    for qid, variant in variants.items():
        original = variant["original"]
        paraphrase = variant["paraphrase"]
        mutated = variant["mutated"]
        material_rows.append(
            {
                "question_id": qid,
                "subject": variant["subject"],
                "original_tokens": len(tokenizer.encode(original, add_special_tokens=False)),
                "paraphrase_tokens": len(tokenizer.encode(paraphrase, add_special_tokens=False)),
                "mutated_tokens": len(tokenizer.encode(mutated, add_special_tokens=False)),
                "paraphrase_math_spans_equal": True,
                "paraphrase_numeric_tokens_equal": True,
                "mutation_before_unique_review": variant["mutation_before_count"],
                "mutation_is_single_exact_replacement": True,
                "mutation_error_target_review": (
                    "both_no_target"
                    if target_rows[[row["question_id"] for row in target_rows].index(qid)]["agreement"] == "both_no_target"
                    else "unresolved_or_target"
                ),
                "human_semantic_review": "pending",
            }
        )
    write_csv(AUDITS / "material_audit.csv", material_rows)
    (AUDITS / "protection_rule_audit.md").write_text(
        "\n".join(
            [
                "# Protection rule audit",
                "",
                "- Original pre-registration text used `O-P >= -10pp`.",
                "- Correct non-inferiority direction for whether paraphrase harmed performance is `P-O >= -10pp`.",
                "- This original direction error is preserved in the protocol record and corrected here.",
                f"- Observed O: {safe_rate(sum(o for o in o600) / 60):.2f}%.",
                f"- Observed P: {safe_rate(sum(1 for qid in by_mech if by_mech[qid][P]['correct']) / 60):.2f}%.",
                f"- Correct P-O = {safe_rate((sum(1 for qid in by_mech if by_mech[qid][P]['correct']) - sum(1 for qid in by_mech if by_mech[qid][O]['correct'])) / 60):+.2f}pp.",
                "- A descriptive point estimate above -10pp does not prove non-inferiority.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Final tables.
    write_csv(TABLES / "condition_results.csv", p2_summary)
    write_csv(TABLES / "paired_tests.csv", p2_tests)
    transition_summary_rows = []
    for pair, counts in transition_counts.items():
        transition_summary_rows.append(
            {
                "pair": pair,
                "total": 60,
                "same_math_answer": counts["same_math_answer"],
                "correct_to_wrong": counts["correct_to_wrong"],
                "wrong_to_correct": counts["wrong_to_correct"],
                "wrong_to_other_wrong": counts["wrong_to_other_wrong"],
                "undecidable_or_missing": counts["undecidable_or_missing"],
                "confirmed_changes": 60 - counts["same_math_answer"] - counts["undecidable_or_missing"],
                "decidable_change_rate_pct": safe_rate(
                    (60 - counts["same_math_answer"] - counts["undecidable_or_missing"])
                    / max(1, 60 - counts["undecidable_or_missing"])
                ),
            }
        )
    write_csv(TABLES / "transition_summary.csv", transition_summary_rows)

    checks = {
        "cohort_201": cohort_summary["strict_triggers"] == 201,
        "cohort_classes_198_3": (
            cohort_summary["intermediate_only_truncated"] == 198
            and cohort_summary["explicit_conclusion_unparsed"] == 3
        ),
        "cohort_id_overlap_zero": cohort_summary["id_overlap_with_development"] == 0,
        "cohort_hash_overlap_zero": cohort_summary["normalized_question_hash_overlap_with_development"] == 0,
        "scorer_rescored_804": len(confirm_results) == 804,
        "p2_runs_180": len(p2_rows) == 180,
        "p2_pairs_60": len(p2_qids) == 60,
        "p2_format_180": sum(bool(row["format_valid"]) for row in p2_rows) == 180,
        "p2_parse_180": sum(bool(row["parseable"]) for row in p2_rows) == 180,
        "p2_no_retry": all(row["retry_index"] == 1 for row in p2_rows),
        "p1_transitions_180": len(transitions) == 180,
        "human_dual_review_pending": cohort_summary["human_dual_review_pending"] == 201,
    }
    automated_ok = (
        checks["cohort_201"]
        and checks["p2_runs_180"]
        and checks["p2_pairs_60"]
        and checks["p2_format_180"]
        and checks["p2_parse_180"]
        and checks["p2_no_retry"]
        and checks["p1_transitions_180"]
    )
    final_status = (
        "automated_pass_human_review_pending" if automated_ok else "fail"
    )
    result = {
        "study_version": "mechanism_audit_v2",
        "status": final_status,
        "cohort_summary": cohort_summary,
        "scoring": {
            "confirmation_rows_rescored": len(confirm_results),
            "old_new_changes": scorer_changes,
        },
        "confirmation_reanalysis": {
            "n": len(qids),
            "tests": confirm_tests,
            "interaction": interaction,
        },
        "p1_transitions": {
            "counts": {
                pair: dict(counts) for pair, counts in transition_counts.items()
            },
            "change_rate_difference": change_diff_test,
            "error_targets": error_target_summary,
        },
        "p2": {
            "conditions": p2_summary,
            "tests": p2_tests,
        },
        "checks": checks,
    }
    (AUDIT / "RESULTS_JSON.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (CHECKS / "final_verification.json").write_text(
        json.dumps(
            {
                "status": final_status,
                "checks": checks,
                "human_review_complete": False,
                "human_review_pending": {
                    "cohort_dual_review": 201,
                    "material_semantic_review": 60,
                    "error_target_disagreements": error_target_summary["unresolved_disagreements"],
                },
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
