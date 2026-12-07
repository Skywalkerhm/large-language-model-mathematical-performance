from __future__ import annotations

import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import sympy as sp


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
LAB = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(LAB))

from demo.semstate_reader import solve, status  # noqa: E402
from src.problem_state import propose_problem  # noqa: E402


BASE_RESULTS = REPORTS / "READERPLUS_INDEPENDENT_1024_TEST_1000.json"
BASE_ANALYSIS = REPORTS / "READERPLUS_INDEPENDENT_1024_THREE_MODEL_ANALYSIS.json"
QUESTION_SOURCE = LAB / "data/normalized/math_test_strict_1000_numeric.jsonl"
OUT_JSON = REPORTS / "READERPLUS_OPERATOR_TEST_1000.json"
OUT_JSONL = REPORTS / "READERPLUS_OPERATOR_TEST_1000.jsonl"
OUT_SUMMARY = REPORTS / "READERPLUS_OPERATOR_SUMMARY.json"


INTENT_PATTERNS = {
    "differentiate": re.compile(
        r"\bderivativ(?:e|es)|differentiat\w*|求导|导数|偏导|"
        r"\bd[A-Za-z]\s*/\s*d[A-Za-z]\b|∇",
        re.I,
    ),
    "integrate": re.compile(
        r"∫|\\int(?:\b|_)|"
        r"\b(?:compute|evaluate|find|calculate|determine|take)\s+"
        r"(?:the\s+)?(?:indefinite\s+|definite\s+)?integral\b|"
        r"\bintegrat\w*|\bantiderivative\b|积分",
        re.I,
    ),
    "limit": re.compile(r"\blimit\b|\blim\b|\\lim\b|极限", re.I),
    "summation": re.compile(
        r"\b(?:find|compute|evaluate|calculate|determine)\b"
        r"[^.\n]{0,80}(?:\\sum|∑)|\bsummation\b|求\s*和",
        re.I,
    ),
    "solve_equation": re.compile(
        r"\bsolve\b|\broots?\b|求\s*解|解方程|求\s*[A-Za-z]|"
        r"find\s+(?:the\s+)?(?:smallest|largest|positive|value)",
        re.I,
    ),
    "taylor_polynomial": re.compile(r"\bTaylor\s+polynomial\b|泰勒多项式", re.I),
    "vector_dot": re.compile(r"\bdot\s+product\b|内积|点积|·|⋅", re.I),
    "vector_cross": re.compile(r"\bcross\s+product\b|叉积|×|\\times", re.I),
    "vector_projection_magnitude": re.compile(r"\bprojection\b|投影", re.I),
    "complex_polynomial_roots": re.compile(
        r"\b(?:all\s+)?(?:complex\s+)?roots?\b|复根|根的形式|polar\s+form",
        re.I,
    ),
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def task_has_explicit_intent(task: str, question: str) -> bool:
    pattern = INTENT_PATTERNS.get(task)
    return bool(pattern and pattern.search(question))


def sympify_record(value: str) -> sp.Basic:
    return sp.sympify(value)


def result_values(result: dict[str, Any]) -> list[sp.Basic]:
    canonical = result.get("result_canonical")
    if not canonical:
        return []
    try:
        value = sympify_record(canonical)
    except (TypeError, ValueError, sp.SympifyError):
        return []
    if isinstance(value, sp.FiniteSet):
        return list(value.args)
    if isinstance(value, sp.Tuple):
        return list(value.args)
    return [value]


def symbolically_equal(left: sp.Basic, right: sp.Basic) -> bool:
    if not isinstance(left, sp.Expr) or not isinstance(right, sp.Expr):
        return left == right
    try:
        difference = sp.simplify(left - right)
    except (TypeError, ValueError, NotImplementedError):
        return False
    if difference == 0 or difference.is_zero is True:
        return True
    try:
        difference = sp.simplify(sp.expand_complex(difference))
    except (TypeError, ValueError, NotImplementedError):
        return False
    return difference == 0 or difference.is_zero is True


def map_result_to_options(
    result: dict[str, Any], option_canonicals: list[str]
) -> list[int]:
    values = result_values(result)
    if not values:
        return []
    matches: list[int] = []
    for index, canonical in enumerate(option_canonicals):
        try:
            option = sympify_record(canonical)
        except (TypeError, ValueError, sp.SympifyError):
            continue
        if any(symbolically_equal(option, value) for value in values):
            matches.append(index)
    return matches


def mcnemar_exact(pred_a: dict[str, bool], pred_b: dict[str, bool]) -> dict[str, Any]:
    only_a = only_b = both = neither = 0
    for question_id in pred_a:
        left = bool(pred_a[question_id])
        right = bool(pred_b[question_id])
        if left and right:
            both += 1
        elif left:
            only_a += 1
        elif right:
            only_b += 1
        else:
            neither += 1
    discordant = only_a + only_b
    if discordant:
        observed = math.comb(discordant, only_a)
        tail = sum(
            math.comb(discordant, index)
            for index in range(discordant + 1)
            if math.comb(discordant, index) <= observed
        )
        p_value = min(1.0, tail / (2**discordant))
    else:
        p_value = 1.0
    return {
        "only_a": only_a,
        "only_b": only_b,
        "both": both,
        "neither": neither,
        "mcnemar_exact_p": p_value,
    }


def compact_result(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "has_final_answer": bool(result.get("has_final_answer")),
        "stop_reason": result.get("stop_reason"),
        "route_source": result.get("route_source"),
        "result_plain": result.get("result_plain"),
        "result_canonical": result.get("result_canonical"),
        "input_tokens": int(result.get("input_tokens", 0)),
        "generated_tokens": int(result.get("generated_tokens", 0)),
        "inference_seconds": float(result.get("inference_seconds", 0.0)),
        "load_seconds": float(result.get("load_seconds", 0.0)),
        "verification": result.get("verification"),
        "selected_problem_target": result.get("selected_problem_target"),
        "trace_actions": [
            step.get("action") for step in result.get("trace", []) if step.get("action")
        ],
    }


def main() -> None:
    questions = read_jsonl(QUESTION_SOURCE)
    question_map = {row["id"]: row for row in questions}
    base_doc = read_json(BASE_RESULTS)
    base_records = base_doc["records"]
    base_map = {row["id"]: row for row in base_records}
    analysis = read_json(BASE_ANALYSIS)

    if len(questions) != 1000 or len(base_records) != 1000:
        raise RuntimeError("expected exactly 1,000 questions and baseline records")
    if set(question_map) != set(base_map):
        raise RuntimeError("question IDs do not match the Independent-1024 results")

    runtime_status = status()
    if not runtime_status.get("available"):
        raise RuntimeError(f"Operator runtime is unavailable: {runtime_status}")

    operator_cases: list[dict[str, Any]] = []
    final_records: list[dict[str, Any]] = []
    started = time.perf_counter()

    for position, base in enumerate(base_records, 1):
        question_row = question_map[base["id"]]
        state = propose_problem(question_row["question"])
        proposed = list(state.candidates)
        accepted: list[Any] = []
        rejected: list[dict[str, str]] = []
        seen_targets: set[tuple[str, str | None, str]] = set()

        for candidate in proposed:
            identity = (candidate.task, candidate.variable, candidate.target.canonical)
            if identity in seen_targets:
                continue
            seen_targets.add(identity)
            if not task_has_explicit_intent(candidate.task, question_row["question"]):
                rejected.append(
                    {
                        "task": candidate.task,
                        "target_latex": candidate.target.latex,
                        "reason": "question_does_not_explicitly_request_this_action",
                    }
                )
                continue
            accepted.append(candidate)

        operator_attempts: list[dict[str, Any]] = []
        mapped_options: list[tuple[int, int]] = []
        operator_input_tokens = 0
        operator_generated_tokens = 0
        operator_inference_seconds = 0.0
        operator_load_seconds = 0.0

        for candidate in accepted:
            attempt: dict[str, Any] = {
                "task": candidate.task,
                "variable": candidate.variable,
                "span_index": candidate.span_index,
                "target_latex": candidate.target.latex,
                "target_canonical": candidate.target.canonical,
            }
            try:
                result = solve(
                    candidate.target,
                    max_steps=6,
                    question_context=question_row["question"],
                    hybrid=False,
                )
                attempt.update(compact_result(result))
                operator_input_tokens += int(result.get("input_tokens", 0))
                operator_generated_tokens += int(result.get("generated_tokens", 0))
                operator_inference_seconds += float(result.get("inference_seconds", 0.0))
                operator_load_seconds += float(result.get("load_seconds", 0.0))
                matches = map_result_to_options(result, question_row["candidate_canonical"])
                attempt["mapped_option_indices"] = matches
                attempt["eligible_for_override"] = bool(
                    result.get("has_final_answer")
                    and result.get("route_source") != "native_full_fallback"
                    and (result.get("verification") or {}).get("status") == "verified"
                    and len(matches) == 1
                )
                if attempt["eligible_for_override"]:
                    mapped_options.append((matches[0], len(operator_attempts)))
            except Exception as exc:  # Preserve an audit record; never let this route crash the 1,000 run.
                attempt["error"] = f"{type(exc).__name__}: {exc}"
                attempt["eligible_for_override"] = False
            operator_attempts.append(attempt)

        unique_options = {option for option, _ in mapped_options}
        override_option = next(iter(unique_options)) if len(unique_options) == 1 else None
        final_index = (
            override_option
            if override_option is not None
            else int(base["variant_final_index"])
        )
        changed = final_index != int(base["variant_final_index"])
        final_correct = final_index == int(base["gold_index"])

        record = {
            "id": base["id"],
            "subject": base["subject"],
            "gold_index": base["gold_index"],
            "question": question_row["question"],
            "candidates": question_row["candidates"],
            "candidate_canonical": question_row["candidate_canonical"],
            "independent_final_index": int(base["variant_final_index"]),
            "independent_correct": bool(base["variant_correct"]),
            "operator_final_index": final_index,
            "operator_correct": final_correct,
            "operator_changed": changed,
            "operator_attempted": bool(operator_attempts),
            "operator_override_applied": override_option is not None,
            "operator_proposed_candidates": [
                {
                    "task": candidate.task,
                    "target_latex": candidate.target.latex,
                    "source_span_index": candidate.span_index,
                }
                for candidate in proposed
            ],
            "operator_rejected_candidates": rejected,
            "operator_attempts": operator_attempts,
            "operator_input_tokens": operator_input_tokens,
            "operator_generated_tokens": operator_generated_tokens,
            "operator_inference_seconds": round(operator_inference_seconds, 3),
            "operator_load_seconds": round(operator_load_seconds, 3),
        }
        final_records.append(record)
        if proposed:
            operator_cases.append(record)
        if position % 100 == 0:
            print(
                json.dumps(
                    {
                        "progress": position,
                        "operator_cases_proposed": len(operator_cases),
                        "elapsed_s": round(time.perf_counter() - started, 1),
                    }
                ),
                flush=True,
            )

    wall_seconds = round(time.perf_counter() - started, 3)
    independent_predictions = {
        record["id"]: bool(record["independent_correct"]) for record in final_records
    }
    operator_predictions = {
        record["id"]: bool(record["operator_correct"]) for record in final_records
    }
    native_doc = read_json(REPORTS / "NATIVE_4B_TEST_1000.json")
    deepseek_doc = read_json(REPORTS / "DEEPSEEK_FLASH_41_TEST_1000.json")
    native_predictions = {
        record["id"]: bool(record["correct"]) for record in native_doc["records"]
    }
    deepseek_predictions = {
        record["id"]: bool(record["vote_correct"])
        for record in deepseek_doc["records"]
    }

    subject = defaultdict(
        lambda: {
            "count": 0,
            "readerplus": 0,
            "operator": 0,
            "native": 0,
            "deepseek4": 0,
        }
    )
    for record in final_records:
        row = subject[record["subject"]]
        row["count"] += 1
        row["readerplus"] += int(record["independent_correct"])
        row["operator"] += int(record["operator_correct"])
        row["native"] += int(native_predictions[record["id"]])
        row["deepseek4"] += int(deepseek_predictions[record["id"]])

    attempted = [record for record in final_records if record["operator_attempted"]]
    proposed = [record for record in final_records if record["operator_proposed_candidates"]]
    overridden = [record for record in final_records if record["operator_override_applied"]]
    changed = [record for record in final_records if record["operator_changed"]]
    attempts = [
        attempt
        for record in final_records
        for attempt in record["operator_attempts"]
    ]
    completed_attempts = [
        attempt for attempt in attempts if attempt.get("has_final_answer")
    ]
    verified_attempts = [
        attempt
        for attempt in attempts
        if (attempt.get("verification") or {}).get("status") == "verified"
    ]
    uniquely_mapped_attempts = [
        attempt
        for attempt in attempts
        if len(attempt.get("mapped_option_indices") or []) == 1
    ]

    baseline_metrics = analysis["readerplus"]
    native_metrics = analysis["native_4b"]
    deepseek_metrics = analysis["deepseek_flash_41_four_order"]
    operator_input_tokens = sum(record["operator_input_tokens"] for record in final_records)
    operator_generated_tokens = sum(
        record["operator_generated_tokens"] for record in final_records
    )
    operator_inference_seconds = sum(
        record["operator_inference_seconds"] for record in final_records
    )
    operator_load_seconds = sum(
        record["operator_load_seconds"] for record in final_records
    )
    operator_correct = sum(record["operator_correct"] for record in final_records)
    independent_correct = sum(
        record["independent_correct"] for record in final_records
    )

    summary = {
        "title": "ReaderPlus Independent-1024 + Operator auxiliary experiment",
        "date": "2026-10-24",
        "count": len(final_records),
        "protocol": {
            "reused": [
                "ReaderPlus Independent-1024 result for all 1,000 questions",
                "4B Native four-order result for all 1,000 questions",
                "DeepSeek-Flash 4.1 four-order result for all 1,000 questions",
            ],
            "new_run": (
                "Only the 4B SemState Operator route. A structured target must "
                "(1) be supported by an explicit question-level action intent, "
                "(2) finish with verified symbolic execution, and (3) match exactly "
                "one answer option. Otherwise the saved Independent-1024 answer is "
                "used unchanged."
            ),
            "selection_blind_to_gold": True,
            "label": "ReaderPlus Independent-1024 + Operator (tool-enhanced)",
            "readerplus_runtime": runtime_status,
        },
        "result": {
            "readerplus_correct": independent_correct,
            "readerplus_accuracy": independent_correct / len(final_records),
            "operator_correct": operator_correct,
            "operator_accuracy": operator_correct / len(final_records),
            "delta_correct": operator_correct - independent_correct,
            "delta_accuracy": (operator_correct - independent_correct) / len(final_records),
            "changed_count": len(changed),
            "changed_correct": sum(record["operator_correct"] for record in changed),
            "changed_wrong": sum(
                int(not record["operator_correct"]) for record in changed
            ),
        },
        "operator_funnel": {
            "proposed_question_count": len(proposed),
            "proposed_coverage": len(proposed) / len(final_records),
            "proposed_target_count": sum(
                len(record["operator_proposed_candidates"]) for record in proposed
            ),
            "intent_accepted_question_count": len(attempted),
            "intent_accepted_target_count": len(attempts),
            "rejected_target_count": sum(
                len(record["operator_rejected_candidates"]) for record in final_records
            ),
            "completed_target_count": len(completed_attempts),
            "verified_target_count": len(verified_attempts),
            "uniquely_mapped_target_count": len(uniquely_mapped_attempts),
            "override_question_count": len(overridden),
            "override_rate_all_questions": len(overridden) / len(final_records),
            "attempted_subset_before_correct": sum(
                record["independent_correct"] for record in attempted
            ),
            "attempted_subset_after_correct": sum(
                record["operator_correct"] for record in attempted
            ),
            "attempted_subset_count": len(attempted),
        },
        "incremental_operator_cost": {
            "input_tokens": operator_input_tokens,
            "generated_tokens": operator_generated_tokens,
            "total_tokens": operator_input_tokens + operator_generated_tokens,
            "inference_seconds": round(operator_inference_seconds, 3),
            "model_load_seconds": round(operator_load_seconds, 3),
            "evaluation_wall_seconds": wall_seconds,
        },
        "comparison": {
            "readerplus_1024": {
                "correct": independent_correct,
                "accuracy": independent_correct / len(final_records),
                "input_tokens": baseline_metrics["reader_feature_input_tokens"]
                + baseline_metrics["native_input_tokens"],
                "generated_tokens": baseline_metrics["native_generated_tokens"],
                "total_tokens": baseline_metrics["total_tokens"],
                "seconds": baseline_metrics["seconds"],
            },
            "readerplus_operator": {
                "correct": operator_correct,
                "accuracy": operator_correct / len(final_records),
                "input_tokens": baseline_metrics["reader_feature_input_tokens"]
                + baseline_metrics["native_input_tokens"]
                + operator_input_tokens,
                "generated_tokens": baseline_metrics["native_generated_tokens"]
                + operator_generated_tokens,
                "total_tokens": baseline_metrics["total_tokens"]
                + operator_input_tokens
                + operator_generated_tokens,
                "seconds": baseline_metrics["seconds"] + operator_inference_seconds,
            },
            "native_4b": native_metrics,
            "deepseek_flash_41_four_order": deepseek_metrics,
        },
        "pairwise": {
            "operator_vs_readerplus_1024": mcnemar_exact(
                operator_predictions, independent_predictions
            ),
            "operator_vs_native": mcnemar_exact(
                operator_predictions, native_predictions
            ),
            "operator_vs_deepseek4": mcnemar_exact(
                operator_predictions, deepseek_predictions
            ),
        },
        "subject": dict(sorted(subject.items())),
        "cases": operator_cases,
        "conclusion": {
            "accuracy_change": "Only +1/1,000 (+0.10 percentage point); not evidence of broad improvement.",
            "coverage": (
                f"Only {len(proposed)}/1,000 questions yield any structured target; after the "
                f"explicit-intent guard only {len(attempts)} targets execute, and "
                f"{len(uniquely_mapped_attempts)} produces a verified unique option."
            ),
            "bottleneck": (
                "The bottleneck is problem-to-formula interpretation and operator coverage, "
                "not symbolic execution speed."
            ),
            "interpretation": (
                "This experiment tests ReaderPlus Independent-1024 plus an external symbolic "
                "operator. It must "
                "not be presented as a pure Reader result or as an apples-to-apples no-tool model."
            ),
        },
    }

    OUT_JSONL.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in final_records),
        encoding="utf-8",
    )
    OUT_JSON.write_text(
        json.dumps(
            {
                **{key: value for key, value in summary.items() if key != "cases"},
                "records": final_records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    OUT_SUMMARY.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "readerplus_correct": independent_correct,
                "operator_correct": operator_correct,
                "delta_correct": operator_correct - independent_correct,
                "proposed_questions": len(proposed),
                "attempted_questions": len(attempted),
                "overridden_questions": len(overridden),
                "operator_input_tokens": operator_input_tokens,
                "operator_generated_tokens": operator_generated_tokens,
                "operator_inference_seconds": round(operator_inference_seconds, 3),
                "wall_seconds": wall_seconds,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_JSONL}")
    print(f"wrote {OUT_SUMMARY}")


if __name__ == "__main__":
    main()
