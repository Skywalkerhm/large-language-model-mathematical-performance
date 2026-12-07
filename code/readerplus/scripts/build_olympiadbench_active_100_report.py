from __future__ import annotations

import hashlib
import html
import json
import math
import sys
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.open_math import (  # noqa: E402
    ParsedMathAnswer,
    answers_equivalent,
    parse_math_answer,
    select_plurality,
)


REPORTS = ROOT / "reports"
DATA = ROOT / "data" / "independent" / "olympiadbench" / "ACTIVE_100_NUMERIC.jsonl"
NATIVE = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER_FINAL.json"
DEEPSEEK = REPORTS / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK_FINAL.json"
DEEPSEEK_INITIAL = REPORTS / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK.json"
NATIVE_JSONL = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER_FINAL.jsonl"
DEEPSEEK_JSONL = REPORTS / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK_FINAL.jsonl"
OUT_JSON = REPORTS / "OLYMPIADBENCH_ACTIVE_100_COMPARISON.json"
OUT_HTML = REPORTS / "OLYMPIADBENCH_ACTIVE_100_COMPARISON.html"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def answer_record(answer: ParsedMathAnswer | None) -> dict | None:
    if answer is None:
        return None
    return {
        "raw": answer.raw,
        "latex": answer.latex,
        "canonical": answer.canonical,
        "parse_method": answer.parse_method,
    }


def parse_recorded_answer(record: dict | None) -> ParsedMathAnswer | None:
    if record is None:
        return None
    latex = record.get("latex")
    if not latex:
        return None
    return parse_math_answer(f"Final answer: \\boxed{{{latex}}}")


def original_native_answer(draft: dict) -> ParsedMathAnswer | None:
    parsed = parse_math_answer(draft.get("text") or "")
    if parsed is not None:
        return parsed
    finalization = draft.get("finalization") or {}
    return parse_math_answer(finalization.get("content") or "")


def original_deepseek_answer(sample: dict) -> ParsedMathAnswer | None:
    parsed = parse_math_answer(sample.get("content") or "")
    if parsed is not None:
        return parsed
    finalization = sample.get("finalization") or {}
    return parse_math_answer(finalization.get("content") or "")


def gold_answers(row: dict) -> list[ParsedMathAnswer]:
    parsed = []
    for raw in row["final_answers"]:
        answer = parse_math_answer(f"Final answer: \\boxed{{{raw}}}")
        if answer is None:
            raise RuntimeError(f"gold answer parse failure for {row['id']}: {raw!r}")
        parsed.append(answer)
    return parsed


def is_correct(
    prediction: ParsedMathAnswer | None, gold: list[ParsedMathAnswer]
) -> bool:
    if prediction is None:
        return False
    return any(answers_equivalent(prediction, answer) for answer in gold)


def mcnemar(left: dict[str, bool], right: dict[str, bool]) -> dict:
    only_left = only_right = both = neither = 0
    for question_id in left:
        a = bool(left[question_id])
        b = bool(right[question_id])
        if a and b:
            both += 1
        elif a:
            only_left += 1
        elif b:
            only_right += 1
        else:
            neither += 1
    discordant = only_left + only_right
    if discordant:
        observed = math.comb(discordant, only_left)
        tail = sum(
            math.comb(discordant, index)
            for index in range(discordant + 1)
            if math.comb(discordant, index) <= observed
        )
        p_value = min(1.0, tail / (2**discordant))
    else:
        p_value = 1.0
    return {
        "only_left": only_left,
        "only_right": only_right,
        "both": both,
        "neither": neither,
        "mcnemar_exact_p": p_value,
    }


def wilson(successes: int, total: int) -> list[float]:
    if total == 0:
        return [0.0, 0.0]
    z = 1.959963984540054
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = (
        z
        * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
        / denominator
    )
    return [max(0.0, center - margin), min(1.0, center + margin)]


def pct(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def number(value: float | int, digits: int = 0) -> str:
    return f"{value:,.{digits}f}"


def build() -> None:
    rows = read_jsonl(DATA)
    native_summary = json.loads(NATIVE.read_text(encoding="utf-8"))
    deepseek_summary = json.loads(DEEPSEEK.read_text(encoding="utf-8"))
    deepseek_initial = json.loads(DEEPSEEK_INITIAL.read_text(encoding="utf-8"))
    native_records = {record["id"]: record for record in native_summary["records"]}
    deepseek_records = {
        record["id"]: record for record in deepseek_summary["records"]
    }
    if set(native_records) != {row["id"] for row in rows}:
        raise RuntimeError("native records do not match the frozen 100 questions")
    if set(deepseek_records) != {row["id"] for row in rows}:
        raise RuntimeError("deepseek records do not match the frozen 100 questions")

    predictions = {
        "native": {},
        "readerplus": {},
        "readerplus_operator": {},
        "deepseek": {},
    }
    correctness = {name: {} for name in predictions}
    subjects = defaultdict(
        lambda: {
            "count": 0,
            "native": 0,
            "readerplus": 0,
            "readerplus_operator": 0,
            "deepseek": 0,
        }
    )
    examples = []
    native_direct_final = 0
    native_truncated = 0
    deepseek_direct_final = 0
    deepseek_truncated = 0
    native_finalization_calls = 0
    deepseek_finalization_calls = 0
    unique_answer_distribution = defaultdict(int)
    oracle_at_four = 0
    native_resolved_reader_correct = 0
    native_resolved_reader_wrong = 0
    native_unresolved_reader_correct = 0
    native_unresolved_reader_wrong = 0
    first_draft_tiebreak_correct = 0
    reader_consensus_correct = 0
    reader_consensus_total = 0
    reader_mixed_correct = 0
    reader_mixed_total = 0
    deepseek_oracle_at_four = 0
    oracle_both = 0
    oracle_native_only = 0
    oracle_deepseek_only = 0
    oracle_neither = 0
    both_correct_count = 0
    reader_only_correct_count = 0
    deepseek_only_correct_count = 0
    neither_correct_count = 0

    for row in rows:
        native = native_records[row["id"]]
        deepseek = deepseek_records[row["id"]]
        gold = gold_answers(row)

        native_answers = []
        for draft in native["drafts"]:
            direct = parse_math_answer(draft.get("text") or "")
            native_direct_final += int(direct is not None)
            native_truncated += int(
                int(draft.get("generated_tokens", 0)) >= 512
            )
            finalization = draft.get("finalization") or {}
            if finalization:
                native_finalization_calls += 1
            native_answers.append(original_native_answer(draft))
        native_answer, native_clusters, native_resolved = select_plurality(
            native_answers
        )
        valid_native_answers = [answer for answer in native_answers if answer is not None]
        unique_native_answers = []
        for answer in valid_native_answers:
            if not any(
                answers_equivalent(answer, representative)
                for representative in unique_native_answers
            ):
                unique_native_answers.append(answer)
        unique_answer_distribution[len(unique_native_answers)] += 1
        if any(is_correct(answer, gold) for answer in valid_native_answers):
            oracle_at_four += 1

        readerplus_answer = parse_recorded_answer(
            (native.get("readerplus") or {}).get("answer")
        )
        readerplus_operator_answer = parse_recorded_answer(
            (native.get("readerplus_operator") or {}).get("answer")
        )

        deepseek_answers = []
        for sample in deepseek["samples"]:
            direct = parse_math_answer(sample.get("content") or "")
            deepseek_direct_final += int(direct is not None)
            deepseek_truncated += int(sample.get("finish_reason") == "length")
            finalization = sample.get("finalization") or {}
            if finalization:
                deepseek_finalization_calls += 1
            deepseek_answers.append(original_deepseek_answer(sample))
        deepseek_answer, deepseek_clusters, deepseek_resolved = select_plurality(
            deepseek_answers
        )
        native_oracle = any(
            is_correct(answer, gold) for answer in native_answers
        )
        deepseek_oracle = any(
            is_correct(answer, gold) for answer in deepseek_answers
        )
        deepseek_oracle_at_four += int(deepseek_oracle)
        oracle_both += int(native_oracle and deepseek_oracle)
        oracle_native_only += int(native_oracle and not deepseek_oracle)
        oracle_deepseek_only += int(deepseek_oracle and not native_oracle)
        oracle_neither += int(not native_oracle and not deepseek_oracle)

        arm_answers = {
            "native": native_answer,
            "readerplus": readerplus_answer,
            "readerplus_operator": readerplus_operator_answer,
            "deepseek": deepseek_answer,
        }
        for arm, answer in arm_answers.items():
            predictions[arm][row["id"]] = answer_record(answer)
            correct = is_correct(answer, gold)
            correctness[arm][row["id"]] = correct
            subjects[row["subject"]][arm] += int(correct)
        subjects[row["subject"]]["count"] += 1

        reader_correct = correctness["readerplus"][row["id"]]
        deepseek_correct = correctness["deepseek"][row["id"]]
        both_correct_count += int(reader_correct and deepseek_correct)
        reader_only_correct_count += int(reader_correct and not deepseek_correct)
        deepseek_only_correct_count += int(deepseek_correct and not reader_correct)
        neither_correct_count += int(
            not reader_correct and not deepseek_correct
        )
        if native_resolved:
            native_resolved_reader_correct += int(reader_correct)
            native_resolved_reader_wrong += int(not reader_correct)
        else:
            native_unresolved_reader_correct += int(reader_correct)
            native_unresolved_reader_wrong += int(not reader_correct)
        first_draft_tiebreak_correct += int(
            is_correct(native_answers[0], gold)
        )
        if len(unique_native_answers) == 1:
            reader_consensus_total += 1
            reader_consensus_correct += int(reader_correct)
        else:
            reader_mixed_total += 1
            reader_mixed_correct += int(reader_correct)

        if len(examples) < 12 and (
            correctness["readerplus"][row["id"]]
            != correctness["native"][row["id"]]
            or correctness["deepseek"][row["id"]]
            != correctness["native"][row["id"]]
        ):
            examples.append(
                {
                    "id": row["id"],
                    "subject": row["subject"],
                    "question": row["question"],
                    "gold": [answer.latex for answer in gold],
                    "native": answer_record(native_answer),
                    "readerplus": answer_record(readerplus_answer),
                    "readerplus_operator": answer_record(readerplus_operator_answer),
                    "deepseek": answer_record(deepseek_answer),
                    "correct": {
                        arm: correctness[arm][row["id"]] for arm in correctness
                    },
                }
            )

    arms = {}
    for arm, prediction_map in predictions.items():
        correct = sum(int(value) for value in correctness[arm].values())
        answered = sum(
            int(prediction is not None) for prediction in prediction_map.values()
        )
        if arm == "native":
            input_tokens = native_summary["native_input_tokens"]
            generated_tokens = native_summary["native_generated_tokens"]
            seconds = sum(
                record["native"]["seconds"] for record in native_records.values()
            )
        elif arm == "readerplus":
            input_tokens = (
                native_summary["native_input_tokens"]
                + native_summary["reader_input_tokens"]
            )
            generated_tokens = native_summary["native_generated_tokens"]
            seconds = sum(
                record["native"]["seconds"] + record["readerplus"]["seconds"]
                for record in native_records.values()
            )
        elif arm == "readerplus_operator":
            input_tokens = (
                native_summary["native_input_tokens"]
                + native_summary["reader_input_tokens"]
                + native_summary["operator_input_tokens"]
            )
            generated_tokens = (
                native_summary["native_generated_tokens"]
                + native_summary["operator_generated_tokens"]
            )
            seconds = sum(
                record["native"]["seconds"]
                + record["readerplus"]["seconds"]
                + record["operator"]["seconds"]
                for record in native_records.values()
            )
        else:
            input_tokens = deepseek_summary["input_tokens"]
            generated_tokens = deepseek_summary["generated_tokens"]
            seconds = deepseek_summary["api_latency_sum_seconds"]
        arms[arm] = {
            "correct": correct,
            "accuracy": correct / len(rows),
            "wilson_95": wilson(correct, len(rows)),
            "answered": answered,
            "answered_rate": answered / len(rows),
            "conditional_accuracy": correct / answered if answered else 0.0,
            "abstained": len(rows) - answered,
            "input_tokens": input_tokens,
            "generated_tokens": generated_tokens,
            "total_tokens": input_tokens + generated_tokens,
            "seconds": round(seconds, 3),
        }

    labels = {
        "native": "4B Native",
        "readerplus": "ReaderPlus Independent-1024 Active",
        "readerplus_operator": "ReaderPlus Independent-1024 Active + Operator",
        "deepseek": "DeepSeek-Flash 4.1",
    }
    pairwise = {
        "readerplus_vs_native": mcnemar(
            correctness["readerplus"], correctness["native"]
        ),
        "deepseek_vs_native": mcnemar(
            correctness["deepseek"], correctness["native"]
        ),
        "readerplus_vs_deepseek": mcnemar(
            correctness["readerplus"], correctness["deepseek"]
        ),
        "operator_vs_readerplus": mcnemar(
            correctness["readerplus_operator"], correctness["readerplus"]
        ),
    }

    summary = {
        "title": "OlympiadBench 100 open-answer active-solve comparison",
        "date": "2026-10-24",
        "task": (
            "Open-answer active solve on 100 frozen strict-clean single-answer "
            "Numerical OlympiadBench questions"
        ),
        "protocol": {
            "questions": 100,
            "subject_counts": dict(
                sorted(
                    {
                        subject: values["count"]
                        for subject, values in subjects.items()
                    }.items()
                )
            ),
            "drafts_per_question": 4,
            "reasoning_token_cap": 512,
            "finalization_token_cap": 32,
            "native_and_readerplus_share_drafts": True,
            "operator_selection_blind_to_gold": True,
            "no_options_provided": True,
            "grading": (
                "Symbolic final-answer equivalence after parsing the last boxed "
                "answer; missing or unparsed final answers count as incorrect."
            ),
            "data_sha256": sha256(DATA),
            "native_prediction_sha256": sha256(NATIVE_JSONL),
            "deepseek_prediction_sha256": sha256(DEEPSEEK_JSONL),
        },
        "reasoning_output": {
            "native_drafts_with_direct_final": native_direct_final,
            "native_drafts_total": 400,
            "native_direct_final_rate": native_direct_final / 400,
            "native_truncated_drafts": native_truncated,
            "native_truncation_rate": native_truncated / 400,
            "native_finalization_calls": native_finalization_calls,
            "deepseek_drafts_with_direct_final": deepseek_direct_final,
            "deepseek_drafts_total": 400,
            "deepseek_direct_final_rate": deepseek_direct_final / 400,
            "deepseek_truncated_drafts": deepseek_truncated,
            "deepseek_truncation_rate": deepseek_truncated / 400,
            "deepseek_finalization_calls": deepseek_finalization_calls,
        },
        "arms": arms,
        "labels": labels,
        "pairwise": pairwise,
        "subjects": dict(sorted(subjects.items())),
        "operator": {
            "applied": sum(
                int(record["operator"]["applied"])
                for record in native_records.values()
            ),
            "proposed_questions": sum(
                int(record["operator"]["proposed_count"] > 0)
                for record in native_records.values()
            ),
            "accepted_targets": sum(
                record["operator"]["accepted_target_count"]
                for record in native_records.values()
            ),
        },
        "failure_analysis": {
            "oracle_at_four_questions": oracle_at_four,
            "oracle_at_four_accuracy": oracle_at_four / len(rows),
            "no_correct_draft_questions": len(rows) - oracle_at_four,
            "deepseek_oracle_at_four_questions": deepseek_oracle_at_four,
            "deepseek_oracle_at_four_accuracy": deepseek_oracle_at_four / len(rows),
            "oracle_overlap": {
                "both": oracle_both,
                "native_only": oracle_native_only,
                "deepseek_only": oracle_deepseek_only,
                "neither": oracle_neither,
            },
            "correct_overlap": {
                "both": both_correct_count,
                "readerplus_only": reader_only_correct_count,
                "deepseek_only": deepseek_only_correct_count,
                "neither": neither_correct_count,
            },
            "reader_correct_over_oracle": (
                arms["readerplus"]["correct"] / oracle_at_four
                if oracle_at_four
                else 0.0
            ),
            "unique_native_answer_distribution": {
                str(key): value
                for key, value in sorted(unique_answer_distribution.items())
            },
            "native_resolved_questions": arms["native"]["answered"],
            "native_unresolved_questions": 100 - arms["native"]["answered"],
            "reader_on_native_resolved": {
                "correct": native_resolved_reader_correct,
                "wrong": native_resolved_reader_wrong,
            },
            "reader_on_native_unresolved": {
                "correct": native_unresolved_reader_correct,
                "wrong": native_unresolved_reader_wrong,
            },
            "first_draft_tiebreak_correct": first_draft_tiebreak_correct,
            "reader_consensus_subset": {
                "questions": reader_consensus_total,
                "correct": reader_consensus_correct,
                "accuracy": (
                    reader_consensus_correct / reader_consensus_total
                    if reader_consensus_total
                    else 0.0
                ),
            },
            "reader_disagreement_subset": {
                "questions": reader_mixed_total,
                "correct": reader_mixed_correct,
                "accuracy": (
                    reader_mixed_correct / reader_mixed_total
                    if reader_mixed_total
                    else 0.0
                ),
            },
            "diagnosis": [
                "The candidate generator is the main ceiling: only 42/100 questions have any correct draft.",
                "Reader fixes 9 questions and breaks 9 questions relative to strict Native plurality.",
                "On the 20 Native unresolved/tied questions, Reader gets only 2 correct, so forcing an answer hurts precision.",
                "A naive first-draft tie break gets 33/100, above Reader's 28/100.",
                "Reader performs better on unanimous drafts than on disagreement; it has little reliable verification signal for mixed candidates.",
                "Reader was trained on four distinct multiple-choice options, but receives duplicate answers, missing answers, and correlated drafts here.",
                "Operator has zero eligible targets on this 100-question open-answer sample.",
            ],
        },
        "timing": {
            "deepseek_initial_wall_seconds": deepseek_initial["wall_seconds"],
            "deepseek_finalization_wall_seconds": deepseek_summary["wall_seconds"],
            "deepseek_total_wall_seconds": round(
                deepseek_initial["wall_seconds"]
                + deepseek_summary["wall_seconds"],
                3,
            ),
            "deepseek_cumulative_api_latency_seconds": deepseek_summary[
                "api_latency_sum_seconds"
            ],
            "note": (
                "The DeepSeek table value is cumulative per-call latency. "
                "Actual wall time with 8/16 workers is reported separately."
            ),
        },
        "examples": examples,
        "caveats": [
            "This is a different task from the earlier four-choice MATH benchmark; accuracy numbers are not directly comparable.",
            "The 100-question sample is limited to single-answer Numerical OlympiadBench items.",
            "Automatic symbolic grading can miss equivalent forms that the parser does not recognize; all misses should be manually spot-checked.",
            "Native and ReaderPlus share the same four Native drafts. DeepSeek uses four independent API samples.",
            "Time and token totals mix local GPU generation with remote API latency and are descriptive, not a hardware-neutral cost benchmark.",
            "Public OlympiadBench contamination in foundation-model pretraining cannot be ruled out.",
        ],
    }
    OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    arm_order = ["readerplus_operator", "readerplus", "deepseek", "native"]
    cards = "".join(
        (
            f'<div class="card"><small>{html.escape(labels[arm])}</small>'
            f'<div class="big">{pct(arms[arm]["accuracy"])}</div>'
            f'<div class="sub">{arms[arm]["correct"]}/100 · '
            f'{arms[arm]["answered"]} 题有可解析答案</div></div>'
        )
        for arm in arm_order
    )
    arm_rows = "".join(
        (
            "<tr>"
            f"<td><b>{html.escape(labels[arm])}</b></td>"
            f"<td>{arms[arm]['correct']}/100</td>"
            f"<td><b>{pct(arms[arm]['accuracy'])}</b><br>"
            f"<small>{pct(arms[arm]['wilson_95'][0])}–"
            f"{pct(arms[arm]['wilson_95'][1])}</small></td>"
            f"<td>{pct(arms[arm]['conditional_accuracy'])}<br>"
            f"<small>{arms[arm]['correct']}/{arms[arm]['answered']}</small></td>"
            f"<td>{arms[arm]['answered']}<br><small>abstain {arms[arm]['abstained']}</small></td>"
            f"<td>{number(arms[arm]['input_tokens'])}</td>"
            f"<td>{number(arms[arm]['generated_tokens'])}</td>"
            f"<td>{number(arms[arm]['total_tokens'])}</td>"
            f"<td>{arms[arm]['seconds']:,.1f}s</td>"
            "</tr>"
        )
        for arm in arm_order
    )
    subject_rows = "".join(
        (
            "<tr>"
            f"<td>{html.escape(subject)}</td><td>{values['count']}</td>"
            f"<td>{values['readerplus_operator']}/{values['count']}</td>"
            f"<td>{values['readerplus']}/{values['count']}</td>"
            f"<td>{values['deepseek']}/{values['count']}</td>"
            f"<td>{values['native']}/{values['count']}</td>"
            "</tr>"
        )
        for subject, values in sorted(subjects.items())
    )
    pair_rows = "".join(
        (
            "<tr>"
            f"<td>{name}</td><td>{data['only_left']}</td>"
            f"<td>{data['only_right']}</td><td>{data['both']}</td>"
            f"<td>{data['mcnemar_exact_p']:.3f}</td></tr>"
        )
        for name, data in (
            ("ReaderPlus vs Native", pairwise["readerplus_vs_native"]),
            ("DeepSeek vs Native", pairwise["deepseek_vs_native"]),
            ("ReaderPlus vs DeepSeek", pairwise["readerplus_vs_deepseek"]),
            ("Operator vs ReaderPlus", pairwise["operator_vs_readerplus"]),
        )
    )
    example_rows = []
    for example in examples[:8]:
        example_rows.append(
            "<tr>"
            f"<td>{html.escape(example['id'].split('/')[-1])}</td>"
            f"<td>{html.escape(example['subject'])}</td>"
            f"<td>{html.escape(example['gold'][0])}</td>"
            f"<td>{html.escape((example['native'] or {}).get('latex', '—'))}</td>"
            f"<td>{html.escape((example['readerplus'] or {}).get('latex', '—'))}</td>"
            f"<td>{html.escape((example['deepseek'] or {}).get('latex', '—'))}</td>"
            "</tr>"
        )

    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OlympiadBench 100 · 开放题主动求解对比</title>
<style>
:root{{--ink:#122238;--muted:#65758a;--line:#dbe4ef;--bg:#f3f7fb;--blue:#1d4ed8;--teal:#0f766e;--orange:#c2410c;--green:#15803d;--shadow:0 14px 34px rgba(17,38,65,.08)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.62}}.page{{max-width:1240px;margin:auto;padding:26px}}
.hero{{padding:44px;border-radius:28px;color:#fff;background:linear-gradient(130deg,#07192d,#123b63 58%,#0f766e);box-shadow:var(--shadow)}}.eyebrow{{font-size:12px;letter-spacing:.14em;color:#a7f3d0;font-weight:800}}.hero h1{{font-size:clamp(30px,4.4vw,50px);line-height:1.12;letter-spacing:-.035em;margin:10px 0}}.hero h1 span{{color:#99f6e4}}.hero p{{max-width:980px;color:#dbeafe;margin:0}}.pills{{display:flex;flex-wrap:wrap;gap:9px;margin-top:20px}}.pill{{padding:6px 12px;border-radius:99px;background:rgba(255,255,255,.11);border:1px solid rgba(255,255,255,.23);font-size:12px;font-weight:700}}
.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px}}.card,.panel,.table-wrap{{background:#fff;border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}}.card{{padding:18px}}.card small{{display:block;color:var(--muted);font-weight:750;min-height:40px}}.big{{font-size:32px;font-weight:850;line-height:1.2;margin-top:4px}}.sub{{font-size:12px;color:var(--muted)}}
.section{{margin-top:30px}}.section-head{{display:flex;justify-content:space-between;align-items:end;gap:16px;margin-bottom:13px}}.section-index{{font-size:12px;letter-spacing:.13em;color:var(--blue);font-weight:800}}.section h2{{font-size:28px;margin:2px 0 0;letter-spacing:-.025em}}.section-head p{{max-width:650px;text-align:right;color:var(--muted);font-size:14px;margin:0}}
.table-wrap{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:12px 14px;text-align:left;border-bottom:1px solid #edf1f6;vertical-align:top}}th{{background:#f8fafc;color:#475569;font-size:11px;letter-spacing:.05em;text-transform:uppercase}}tr:last-child td{{border-bottom:0}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.panel{{padding:20px}}.panel h3{{margin:0 0 10px;font-size:17px}}.callout{{margin-top:14px;padding:16px 18px;border-radius:15px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a;font-size:14px}}.callout.warn{{background:#fff7ed;border-color:#fed7aa;color:#7c2d12}}.callout.ok{{background:#f0fdf4;border-color:#bbf7d0;color:#14532d}}
.funnel{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}.step{{background:#f8fafc;border:1px solid var(--line);border-radius:14px;padding:14px}}.step b{{display:block;font-size:24px}}.step small{{display:block;color:var(--muted)}}.footer{{text-align:center;color:var(--muted);font-size:12px;margin:30px 0 10px}}
@media(max-width:900px){{.summary{{grid-template-columns:1fr 1fr}}.two{{grid-template-columns:1fr}}.section-head{{display:block}}.section-head p{{text-align:left;margin-top:6px}}.funnel{{grid-template-columns:1fr 1fr}}}}@media(max-width:560px){{.page{{padding:12px}}.hero{{padding:28px 22px}}.summary,.funnel{{grid-template-columns:1fr}}}}
</style></head><body><div class="page">
<header class="hero"><div class="eyebrow">OLYMPIADBENCH · OPEN-ANSWER ACTIVE SOLVE · 2026-10-24</div>
<h1>100 道开放题<br><span>四个系统主动求解对比</span></h1>
<p>题目只给模型，不提供四个选项。Native 与 ReaderPlus 共用同一批 4 份 Native draft；DeepSeek 使用 4 份独立 API draft。所有系统先最多生成 512 Token 推理，再对缺失最终答案的 draft 执行一次最多 32 Token 的“只输出 boxed 最终答案”补全。</p>
<div class="pills"><span class="pill">100 题</span><span class="pill">OlympiadBench strict-clean</span><span class="pill">单答案 Numerical</span><span class="pill">4 drafts / question</span><span class="pill">512 + 32 Token</span><span class="pill">gold-blind generation</span></div></header>
<div class="summary">{cards}</div>

<section class="section"><div class="section-head"><div><div class="section-index">01 / 主结果</div><h2>主动求解准确率</h2></div><p>缺失或无法解析的最终答案按答错计；括号内为 95% Wilson 区间。</p></div>
<div class="table-wrap"><table><thead><tr><th>系统</th><th>正确</th><th>总体准确率</th><th>已作答准确率</th><th>可解析/abstain</th><th>输入 Token</th><th>输出 Token</th><th>总 Token</th><th>记录时间</th></tr></thead><tbody>{arm_rows}</tbody></table></div>
<div class="callout warn"><strong>不能与之前的四选一分数直接比较。</strong> 这里是完全开放题：模型必须自己生成答案，不能从四个给定候选中判断。OlympiadBench 难度显著高于原 MATH test 四选一。DeepSeek 表中 {arms['deepseek']['seconds']:,.1f}s 是累计请求延迟；8/16 并发下的实际 wall time 约为 {summary['timing']['deepseek_total_wall_seconds']:,.1f}s。</div></section>

<section class="section"><div class="section-head"><div><div class="section-index">02 / 推理产出</div><h2>模型是否把推理收束到最终答案</h2></div><p>这一步衡量格式与推理收束，不等同于推理步骤正确率。</p></div>
<div class="panel"><div class="funnel">
<div class="step"><b>{native_direct_final}/400</b><small>4B 原始 draft 直接含可解析答案<br>{pct(native_direct_final/400)}</small></div>
<div class="step"><b>{deepseek_direct_final}/400</b><small>DeepSeek 原始 draft 直接含可解析答案<br>{pct(deepseek_direct_final/400)}</small></div>
<div class="step"><b>{native_truncated}/400</b><small>4B draft 达到 512 Token 上限</small></div>
<div class="step"><b>{deepseek_truncated}/400</b><small>DeepSeek 因长度结束</small></div>
</div><div class="callout">补全调用：4B 共 {native_finalization_calls} 次，DeepSeek 共 {deepseek_finalization_calls} 次。补全只读取模型自己的 partial draft，不读取 gold answer。</div></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">03 / 判断模块</div><h2>Reader 是否比 Native 多选对</h2></div><p>ReaderPlus 和 Native 使用完全相同的四份 Native drafts。</p></div>
<div class="two"><div class="panel"><h3>判断增益</h3><p>Native 四 draft 多数答案：<b>{arms['native']['correct']}/100</b>。ReaderPlus Reader 选择：<b>{arms['readerplus']['correct']}/100</b>。净变化 <b>{arms['readerplus']['correct']-arms['native']['correct']:+d}</b> 题。</p><p>ReaderPlus + Operator：<b>{arms['readerplus_operator']['correct']}/100</b>，相对 ReaderPlus 净变化 <b>{arms['readerplus_operator']['correct']-arms['readerplus']['correct']:+d}</b> 题。</p><div class="callout warn">ReaderPlus 把可作答数从 {arms['native']['answered']} 提到 {arms['readerplus']['answered']}，但净正确数没有增加：新增的强行选择并没有转化成正确率。</div></div>
<div class="panel"><h3>配对检验</h3><table><tbody>{pair_rows}</tbody></table></div></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">04 / 原因</div><h2>为什么 ReaderPlus 没有超过 Native</h2></div><p>相同 drafts 下，差异只来自 Reader 的最终选择。</p></div>
<div class="two">
<div class="panel"><h3>生成上限已经很低</h3><p>4 份 Native draft 中，只有 <b>{oracle_at_four}/100</b> 道题至少有一份答案正确；其余 <b>{100-oracle_at_four}</b> 道题无论 Reader 怎么选都不可能答对。</p><p>Reader 在这 {oracle_at_four} 道“有正确答案”的题中选对 <b>{arms['readerplus']['correct']}</b> 道，占 <b>{pct(summary['failure_analysis']['reader_correct_over_oracle'])}</b>。因此第一瓶颈是生成，第二瓶颈才是选择。</p></div>
<div class="panel"><h3>Reader 把平票变成了错误猜测</h3><p>Native 严格多数只答 80 题；Reader 答满 100 题。Native 未决的 20 题中，Reader 只答对 <b>{native_unresolved_reader_correct}</b> 道、答错 <b>{native_unresolved_reader_wrong}</b> 道。</p><p>在 Native 已决的 80 题中，Reader 为 <b>{native_resolved_reader_correct}</b> 对、<b>{native_resolved_reader_wrong}</b> 错。逐题净效果正好抵消：修对 9、改错 9。</p></div>
</div>
<div class="callout warn"><strong>核心差距在生成层：</strong>4B 四份 draft 的 oracle@4 只有 <b>{oracle_at_four}/100</b>，DeepSeek 为 <b>{deepseek_oracle_at_four}/100</b>。DeepSeek 独有答对 <b>{deepseek_only_correct_count}</b> 题，ReaderPlus 独有答对仅 <b>{reader_only_correct_count}</b> 题。即使 Reader 能完美选对 4B 的 {oracle_at_four} 道候选题，上限仍然低于 DeepSeek 实际达到的 {arms['deepseek']['correct']} 道。</div>
<div class="callout"><strong>分布不匹配：</strong>Reader 训练时看到的是四个不同选项；开放题里实际输入包含重复答案、缺失答案，以及同一 4B 模型生成的高度相关错误。它没有“以上都不对/abstain”类别，也被强制必须选一个。</div>
<div class="callout"><strong>简单基线反而更高：</strong>四个 draft 平票时若直接取第一份 draft，可得到 <b>{first_draft_tiebreak_correct}/100</b>，高于 Reader 的 <b>{arms['readerplus']['correct']}/100</b>。这说明当前 Reader 的平票决策没有提供有效增益。</div></section>

<section class="section"><div class="section-head"><div><div class="section-index">05 / 学科</div><h2>分类正确数</h2></div><p>100 题按学科分层抽样。</p></div>
<div class="table-wrap"><table><thead><tr><th>学科</th><th>题数</th><th>RP Active + Operator</th><th>RP Active</th><th>DeepSeek</th><th>Native</th></tr></thead><tbody>{subject_rows}</tbody></table></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">06 / 样例</div><h2>最终答案差异</h2></div><p>只展示模型之间正确/错误不同的题目；完整样本在 JSON 中。</p></div>
<div class="table-wrap"><table><thead><tr><th>ID</th><th>学科</th><th>Gold</th><th>Native</th><th>ReaderPlus</th><th>DeepSeek</th></tr></thead><tbody>{''.join(example_rows)}</tbody></table></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">07 / 协议</div><h2>证据边界</h2></div><p>这是主动求解评测，不是四选一排行榜的替代。</p></div>
<div class="two"><div class="panel"><h3>公平性</h3><p>Native 与 ReaderPlus 共用相同 drafts；DeepSeek 同样是四份独立样本。Operator 只在显式目标、验证通过且答案唯一时介入，选择过程不看 gold。</p></div><div class="panel"><h3>限制</h3><p>100 题仅覆盖单答案 Numerical；自动符号评分仍需人工抽查；本地 GPU 与 API 的时间、Token 不能直接当作成本排名；公开题库的预训练污染无法由本地审计排除。</p></div></div></section>
<section class="section"><div class="section-head"><div><div class="section-index">08 / 文件</div><h2>可复核入口</h2></div><p>预测、汇总和生成脚本均保留。</p></div>
<div class="table-wrap"><table><tbody>
<tr><td>固定 100 题</td><td><code>math/readerplus/data/independent/olympiadbench/ACTIVE_100_NUMERIC.jsonl</code></td></tr>
<tr><td>4B + Reader 预测</td><td><code>math/readerplus/reports/OLYMPIADBENCH_ACTIVE_100_NATIVE_READER_FINAL.json</code></td></tr>
<tr><td>DeepSeek 预测</td><td><code>math/readerplus/reports/OLYMPIADBENCH_ACTIVE_100_DEEPSEEK_FINAL.json</code></td></tr>
<tr><td>本次汇总</td><td><code>math/readerplus/reports/OLYMPIADBENCH_ACTIVE_100_COMPARISON.json</code></td></tr>
</tbody></table></div></section>
<div class="footer">OlympiadBench 100 · open-answer active solve · 2026-10-24</div>
</div></body></html>"""
    OUT_HTML.write_text(page, encoding="utf-8")
    print(
        json.dumps(
            {
                "arms": {
                    labels[arm]: {
                        "correct": arms[arm]["correct"],
                        "accuracy": arms[arm]["accuracy"],
                        "answered": arms[arm]["answered"],
                    }
                    for arm in arm_order
                },
                "operator": summary["operator"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_HTML}")


if __name__ == "__main__":
    build()
