from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from run_paired_abc_single import (  # noqa: E402
    NATIVE,
    ReaderV3,
    answers_equivalent,
    finalize_open,
    gold_answer,
    native_choice_once,
    native_reason_choice_once,
    parse_math_answer,
    read_jsonl,
    run_open,
)


DATA_DIR = ROOT / "data" / "paired_math_v2" / "rq3_leakage"
BASE = DATA_DIR / "RQ3_50.jsonl"
NEARMISS = DATA_DIR / "RQ3_50_nearmiss.jsonl"
LEAKAGE = DATA_DIR / "RQ3_50_leakage.jsonl"
REPORTS = ROOT / "reports"
MAX_TOKENS = 1024


def open_eval(question: str, gold) -> dict:
    result = run_open(question, MAX_TOKENS)
    prediction = parse_math_answer(result["text"])
    strict_correct = bool(
        gold is not None
        and prediction is not None
        and answers_equivalent(prediction, gold)
    )
    finalization = None
    e2e_correct = strict_correct
    e2e_prediction = prediction
    if prediction is None:
        finalization = finalize_open(question, result["text"])
        e2e_prediction = parse_math_answer(finalization["text"])
        e2e_correct = bool(
            gold is not None
            and e2e_prediction is not None
            and answers_equivalent(e2e_prediction, gold)
        )
    return {
        **result,
        "prediction": prediction.latex if prediction is not None else None,
        "strict_correct": strict_correct,
        "e2e_correct": e2e_correct,
        "e2e_prediction": e2e_prediction.latex if e2e_prediction is not None else None,
        "finalization": finalization,
    }


def choice_eval(question: str, candidates: list[str], gold_index: int) -> dict:
    direct = native_choice_once(question, candidates)
    direct["correct"] = direct["prediction"] == gold_index
    reason = native_reason_choice_once(question, candidates, MAX_TOKENS)
    strict_prediction = reason["prediction"]
    strict_correct = strict_prediction == gold_index
    finalization = None
    if reason["prediction"] is None:
        from run_paired_abc_single import finalize_choice

        finalization = finalize_choice(question, candidates, reason["text"])
        reason["prediction"] = finalization["prediction"]
    reason["correct"] = reason["prediction"] == gold_index
    reason["strict_correct"] = strict_correct
    reason["strict_prediction"] = strict_prediction
    reason["finalization"] = finalization
    return {"direct": direct, "reason": reason}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=str(BASE))
    parser.add_argument("--nearmiss", default=str(NEARMISS))
    parser.add_argument("--leakage", default=str(LEAKAGE))
    parser.add_argument("--tag", default="READERPLUS_RQ3_LEAKAGE_50")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    base_rows = read_jsonl(Path(args.base))
    nearmiss_by_id = {
        row["id"]: row for row in read_jsonl(Path(args.nearmiss))
    }
    leakage_by_id = {
        row["id"]: row for row in read_jsonl(Path(args.leakage))
    }
    if args.limit:
        base_rows = base_rows[: args.limit]

    out_jsonl = REPORTS / f"{args.tag}.jsonl"
    done = {}
    if out_jsonl.exists():
        for record in read_jsonl(out_jsonl):
            done[record["id"]] = record

    NATIVE.load()
    reader = ReaderV3()
    sink = out_jsonl.open("a", encoding="utf-8")
    started = time.perf_counter()

    for i, row in enumerate(base_rows, 1):
        rid = row["id"]
        if rid in done:
            continue
        gold = gold_answer(row)
        nearmiss = nearmiss_by_id[rid]
        leakage = leakage_by_id[rid]

        # A: original + masked (leakage probe). Both open generation.
        A_orig = open_eval(row["question"], gold)
        A_masked = open_eval(leakage["question_masked"], gold)
        A_masked["memorization_signal"] = A_masked["strict_correct"]

        # B / C on base (random same-style) distractors.
        bc_base = choice_eval(row["question"], row["candidates"], row["gold_index"])
        reader_base = reader.score_order_with_usage(
            row["question"], row["candidates"], (0, 1, 2, 3)
        )

        # B / C on near-wrong distractors (same gold_index).
        bc_near = choice_eval(
            row["question"], nearmiss["candidates"], nearmiss["gold_index"]
        )
        reader_near = reader.score_order_with_usage(
            row["question"], nearmiss["candidates"], (0, 1, 2, 3)
        )

        record = {
            "id": rid,
            "subject": row["subject"],
            "gold_index": row["gold_index"],
            "candidates_base": row["candidates"],
            "candidates_nearmiss": nearmiss["candidates"],
            "A": A_orig,
            "A_masked": A_masked,
            "B_direct_base": bc_base["direct"],
            "B_reason_base": bc_base["reason"],
            "C_base": {
                "prediction": reader_base[0].answer_index,
                "correct": reader_base[0].answer_index == row["gold_index"],
                "probabilities": reader_base[0].probabilities,
                "confidence": reader_base[0].confidence,
                "margin": reader_base[0].margin,
                "input_tokens": reader_base[1],
                "seconds": round(reader_base[2], 4),
            },
            "B_direct_near": bc_near["direct"],
            "B_reason_near": bc_near["reason"],
            "C_near": {
                "prediction": reader_near[0].answer_index,
                "correct": reader_near[0].answer_index == nearmiss["gold_index"],
                "probabilities": reader_near[0].probabilities,
                "confidence": reader_near[0].confidence,
                "margin": reader_near[0].margin,
                "input_tokens": reader_near[1],
                "seconds": round(reader_near[2], 4),
            },
        }
        sink.write(json.dumps(record, ensure_ascii=False) + "\n")
        sink.flush()
        print(
            json.dumps(
                {
                    "id": rid,
                    "A_strict": A_orig["strict_correct"],
                    "A_masked_mem": A_masked["memorization_signal"],
                    "Bd_base": bc_base["direct"]["correct"],
                    "Br_base": bc_base["reason"]["correct"],
                    "Br_base_strict": bc_base["reason"]["strict_correct"],
                    "C_base": record["C_base"]["correct"],
                    "Bd_near": bc_near["direct"]["correct"],
                    "Br_near": bc_near["reason"]["correct"],
                    "Br_near_strict": bc_near["reason"]["strict_correct"],
                    "C_near": record["C_near"]["correct"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        if i % 10 == 0 or i == len(base_rows):
            print(
                json.dumps(
                    {
                        "progress": i,
                        "total": len(base_rows),
                        "elapsed_s": round(time.perf_counter() - started, 1),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )

    sink.close()
    id_order = {row["id"]: index for index, row in enumerate(base_rows)}
    records = [
        record
        for record in (json.loads(x) for x in out_jsonl.read_text(encoding="utf-8").splitlines() if x.strip())
        if record["id"] in id_order
    ]
    records.sort(key=lambda r: id_order[r["id"]])
    n = len(records)

    def pct(key):
        return sum(int(r[key]["correct"]) for r in records) / n if n else 0.0

    summary = {
        "count": n,
        "A_strict": sum(int(r["A"]["strict_correct"]) for r in records),
        "A_strict_pct": sum(int(r["A"]["strict_correct"]) for r in records) / n,
        "A_e2e": sum(int(r["A"]["e2e_correct"]) for r in records),
        "A_e2e_pct": sum(int(r["A"]["e2e_correct"]) for r in records) / n,
        "A_masked_memorization_signal": sum(
            int(r["A_masked"]["memorization_signal"]) for r in records
        ),
        "A_masked_memorization_pct": sum(
            int(r["A_masked"]["memorization_signal"]) for r in records
        ) / n,
        "B_direct_base": sum(int(r["B_direct_base"]["correct"]) for r in records),
        "B_direct_base_pct": pct("B_direct_base"),
        "B_reason_base_strict": sum(
            int(r["B_reason_base"]["strict_correct"]) for r in records
        ),
        "B_reason_base_strict_pct": sum(
            int(r["B_reason_base"]["strict_correct"]) for r in records
        ) / n,
        "B_reason_base_e2e": sum(int(r["B_reason_base"]["correct"]) for r in records),
        "B_reason_base_e2e_pct": pct("B_reason_base"),
        "C_base": sum(int(r["C_base"]["correct"]) for r in records),
        "C_base_pct": pct("C_base"),
        "B_direct_near": sum(int(r["B_direct_near"]["correct"]) for r in records),
        "B_direct_near_pct": pct("B_direct_near"),
        "B_reason_near_strict": sum(
            int(r["B_reason_near"]["strict_correct"]) for r in records
        ),
        "B_reason_near_strict_pct": sum(
            int(r["B_reason_near"]["strict_correct"]) for r in records
        ) / n,
        "B_reason_near_e2e": sum(int(r["B_reason_near"]["correct"]) for r in records),
        "B_reason_near_e2e_pct": pct("B_reason_near"),
        "C_near": sum(int(r["C_near"]["correct"]) for r in records),
        "C_near_pct": pct("C_near"),
        "deltas": {
            "rq1_presentation_strict": (
                sum(int(r["B_reason_base"]["strict_correct"]) for r in records)
                - sum(int(r["A"]["strict_correct"]) for r in records)
            ) / n,
            "rq2_path_reader": (
                sum(int(r["C_base"]["correct"]) for r in records)
                - sum(int(r["B_direct_base"]["correct"]) for r in records)
            ) / n,
            "rq3_candidate_B_reason": (
                sum(int(r["B_reason_near"]["strict_correct"]) for r in records)
                - sum(int(r["B_reason_base"]["strict_correct"]) for r in records)
            ) / n,
            "rq3_candidate_C": (
                sum(int(r["C_near"]["correct"]) for r in records)
                - sum(int(r["C_base"]["correct"]) for r in records)
            ) / n,
            "leakage_memorization_pct": sum(
                int(r["A_masked"]["memorization_signal"]) for r in records
            ) / n,
        },
    }
    out = REPORTS / f"{args.tag}.json"
    out.write_text(
        json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
