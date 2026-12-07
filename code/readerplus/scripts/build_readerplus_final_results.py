from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
NRN = REPORTS / "NRN_TEST_358.json"
FALLBACK = REPORTS / "NRN_FALLBACK_EVAL.json"
SOURCE = ROOT.parent / "semstate_math_lab" / "data" / "normalized" / "math500_five_head_numeric.jsonl"
OUT_JSON = REPORTS / "READERPLUS_TEST_358_FINAL.json"
OUT_JSONL = REPORTS / "READERPLUS_TEST_358_FINAL.jsonl"
CONFLICT_THRESHOLD = 0.70


def pre_fallback_final(record: dict) -> int:
    if record.get("route", "slow") == "fast":
        return int(record["reader_no"]["answer_index"])
    final = int(record["reader_with"]["answer_index"])
    native_final = record.get("native_final_index")
    if (
        native_final is not None
        and native_final != final
        and record["reader_with"]["confidence"] < CONFLICT_THRESHOLD
    ):
        final = int(native_final)
    return final


def main() -> None:
    nrn = json.loads(NRN.read_text(encoding="utf-8"))
    fallback = json.loads(FALLBACK.read_text(encoding="utf-8"))
    source = {
        row["id"]: row
        for row in (
            json.loads(line)
            for line in SOURCE.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    choices = fallback["fallback_choices"]["test"]
    raws = fallback["fallback_raw"]["test"]

    records = []
    for item in nrn["records"]:
        record = dict(item)
        row = source[record["id"]]
        final_before_fallback = pre_fallback_final(record)
        fallback_choice = choices.get(record["id"])
        fallback_applied = False
        final = final_before_fallback
        if record.get("route", "slow") == "slow" and fallback_choice is not None:
            if (
                fallback_choice != final
                and record["reader_with"]["confidence"] < CONFLICT_THRESHOLD
            ):
                final = int(fallback_choice)
                fallback_applied = True

        record.update(
            {
                "question": row["question"],
                "candidates": row["candidates"],
                "gold_answer": row["candidates"][record["gold_index"]],
                "reader_no_answer": row["candidates"][record["reader_no"]["answer_index"]],
                "reader_with_answer": (
                    row["candidates"][record["reader_with"]["answer_index"]]
                    if record.get("reader_with") is not None
                    else None
                ),
                "pre_fallback_final_index": final_before_fallback,
                "fallback_called": fallback_choice is not None,
                "fallback_choice": fallback_choice,
                "fallback_raw": raws.get(record["id"]),
                "fallback_applied": fallback_applied,
                "final_index": final,
                "final_answer": row["candidates"][final],
                "correct": final == record["gold_index"],
                "reader_no_correct": record["reader_no"]["answer_index"] == record["gold_index"],
                "reader_with_correct": (
                    record["reader_with"]["answer_index"] == record["gold_index"]
                    if record.get("reader_with") is not None
                    else None
                ),
                "native_final_correct": (
                    record["native_final_index"] == record["gold_index"]
                    if record.get("native_final_index") is not None
                    else None
                ),
            }
        )
        records.append(record)

    by_route = defaultdict(list)
    for record in records:
        by_route[record.get("route", "slow")].append(record)

    fallback_applied_records = [r for r in records if r["fallback_applied"]]
    fallback_correct = sum(int(r["correct"]) for r in fallback_applied_records)
    fallback_wrong_to_correct = sum(
        int(not r["pre_fallback_final_index"] == r["gold_index"] and r["final_index"] == r["gold_index"])
        for r in fallback_applied_records
    )
    fallback_correct_to_wrong = sum(
        int(r["pre_fallback_final_index"] == r["gold_index"] and r["final_index"] != r["gold_index"])
        for r in fallback_applied_records
    )

    summary = {
        "task": "ReaderPlus (N-R-N + partial-solution fallback) vs 4B Native on MATH-500 numeric four-choice",
        "count": len(records),
        "fast_count": len(by_route.get("fast", [])),
        "slow_count": len(by_route.get("slow", [])),
        "reader_no_correct": sum(int(r["reader_no_correct"]) for r in records),
        "reader_no_accuracy": sum(int(r["reader_no_correct"]) for r in records) / len(records),
        "pre_fallback_correct": sum(
            int(r["pre_fallback_final_index"] == r["gold_index"]) for r in records
        ),
        "pre_fallback_accuracy": sum(
            int(r["pre_fallback_final_index"] == r["gold_index"]) for r in records
        ) / len(records),
        "final_correct": sum(int(r["correct"]) for r in records),
        "final_accuracy": sum(int(r["correct"]) for r in records) / len(records),
        "fast_correct": sum(int(r["correct"]) for r in by_route.get("fast", [])),
        "fast_accuracy": sum(int(r["correct"]) for r in by_route.get("fast", []))
        / max(1, len(by_route.get("fast", []))),
        "slow_correct": sum(int(r["correct"]) for r in by_route.get("slow", [])),
        "slow_accuracy": sum(int(r["correct"]) for r in by_route.get("slow", []))
        / max(1, len(by_route.get("slow", []))),
        "fallback": {
            "called": sum(int(r["fallback_called"]) for r in records),
            "applied": len(fallback_applied_records),
            "applied_correct": fallback_correct,
            "applied_accuracy": fallback_correct / max(1, len(fallback_applied_records)),
            "wrong_to_correct": fallback_wrong_to_correct,
            "correct_to_wrong": fallback_correct_to_wrong,
            "net_correct_gain": fallback_wrong_to_correct - fallback_correct_to_wrong,
        },
        "config": nrn["config"],
        "nrn_seconds": nrn["seconds"],
        "native_main_generated_tokens": nrn["native_generated_tokens"],
        "note": (
            "Gated fallback: only for slow records without a parsed Native final; "
            "replace the current answer only when Reader confidence < 0.70. "
            "Thresholds were fixed on 32 validation questions. The 358-question "
            "test was not used to select thresholds, but fallback was added after "
            "observing the first 358-question run and still needs independent replication."
        ),
        "records": records,
    }

    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_JSONL.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                key: summary[key]
                for key in (
                    "count",
                    "fast_count",
                    "slow_count",
                    "reader_no_correct",
                    "reader_no_accuracy",
                    "pre_fallback_correct",
                    "pre_fallback_accuracy",
                    "final_correct",
                    "final_accuracy",
                    "fast_correct",
                    "fast_accuracy",
                    "slow_correct",
                    "slow_accuracy",
                    "fallback",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print("wrote", OUT_JSON)
    print("wrote", OUT_JSONL)


if __name__ == "__main__":
    main()
