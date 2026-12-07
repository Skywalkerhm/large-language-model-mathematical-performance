from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator, ReaderV3  # noqa: E402
from readerplus.generator import parse_option  # noqa: E402


FAST = 0.40
CONFLICT = 0.70
ANALYSIS_TOKENS = 96
SOLUTION_TOKENS = 1024


def parse_final(text: str) -> int | None:
    match = re.search(r"Final answer:\s*([1-4])", text or "", re.I)
    return int(match.group(1)) - 1 if match else None


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--fast", type=float, default=FAST)
    parser.add_argument("--conflict", type=float, default=CONFLICT)
    parser.add_argument("--analysis-tokens", type=int, default=ANALYSIS_TOKENS)
    parser.add_argument("--solution-tokens", type=int, default=SOLUTION_TOKENS)
    args = parser.parse_args()

    data_path = Path(args.data)
    rows = read_jsonl(data_path)
    if args.limit:
        rows = rows[: args.limit]

    out_jsonl = ROOT / "reports" / f"{args.tag}.jsonl"
    out_json = ROOT / "reports" / f"{args.tag}.json"
    done = set()
    if out_jsonl.exists():
        for line in out_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    done.add(json.loads(line)["id"])
                except Exception:
                    pass

    reader = ReaderV3()
    gen = NativeGenerator()
    started = time.perf_counter()
    sink = out_jsonl.open("a", encoding="utf-8")

    for i, row in enumerate(rows, 1):
        if row["id"] in done:
            continue
        candidates = row["candidates"]
        gold = int(row["gold_index"])
        st = time.perf_counter()
        gen.last_input_tokens = 0
        gen.last_generated_tokens = 0

        no = reader.score(row["question"], candidates)
        if no.confidence >= args.fast:
            record = {
                "id": row["id"],
                "subject": row["subject"],
                "gold_index": gold,
                "route": "fast",
                "reader_no": {
                    "answer_index": no.answer_index,
                    "confidence": no.confidence,
                    "margin": no.margin,
                    "probabilities": no.probabilities,
                },
                "reader_with": None,
                "analysis": None,
                "solution": None,
                "native_final_index": None,
                "conflict": False,
                "corrected": False,
                "pre_fallback_final_index": no.answer_index,
                "fallback_called": False,
                "fallback_choice": None,
                "fallback_raw": None,
                "fallback_applied": False,
                "final_index": no.answer_index,
                "correct": no.answer_index == gold,
                "native_generated_tokens": 0,
                "native_input_tokens": 0,
                "seconds": round(time.perf_counter() - st, 3),
                "solution_max_tokens": args.solution_tokens,
            }
        else:
            analysis = gen.generate_analysis(
                row["question"], candidates, max_new_tokens=args.analysis_tokens
            )
            witha = reader.score(row["question"], candidates, analysis=analysis)
            solution = gen.generate_independent_solution(
                row["question"],
                candidates,
                analysis=analysis,
                max_new_tokens=args.solution_tokens,
            )
            native_final = parse_final(solution)
            conflict = native_final is not None and native_final != witha.answer_index
            pre = witha.answer_index
            corrected = False
            if conflict and witha.confidence < args.conflict:
                pre = native_final
                corrected = True
            fallback_choice = None
            fallback_raw = None
            applied = False
            final = pre
            if native_final is None:
                raw = gen.generate_choice_from_solution(
                    row["question"], candidates, solution
                )
                fallback_raw = raw
                fallback_choice = parse_option(raw)
                if (
                    fallback_choice is not None
                    and fallback_choice != final
                    and witha.confidence < args.conflict
                ):
                    final = fallback_choice
                    applied = True
            record = {
                "id": row["id"],
                "subject": row["subject"],
                "gold_index": gold,
                "route": "slow",
                "reader_no": {
                    "answer_index": no.answer_index,
                    "confidence": no.confidence,
                    "margin": no.margin,
                    "probabilities": no.probabilities,
                },
                "reader_with": {
                    "answer_index": witha.answer_index,
                    "confidence": witha.confidence,
                    "margin": witha.margin,
                    "probabilities": witha.probabilities,
                },
                "analysis": analysis,
                "solution": solution,
                "native_final_index": native_final,
                "conflict": conflict,
                "corrected": corrected,
                "pre_fallback_final_index": pre,
                "fallback_called": native_final is None,
                "fallback_choice": fallback_choice,
                "fallback_raw": fallback_raw,
                "fallback_applied": applied,
                "final_index": final,
                "correct": final == gold,
                "native_generated_tokens": gen.last_generated_tokens,
                "native_input_tokens": gen.last_input_tokens,
                "seconds": round(time.perf_counter() - st, 3),
                "solution_max_tokens": args.solution_tokens,
            }

        sink.write(json.dumps(record, ensure_ascii=False) + "\n")
        sink.flush()
        if i % 10 == 0 or i == len(rows):
            print(
                json.dumps(
                    {
                        "progress": i,
                        "total": len(rows),
                        "elapsed_s": round(time.perf_counter() - started, 1),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )

    sink.close()
    records = [
        json.loads(x)
        for x in out_jsonl.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    by = defaultdict(list)
    for r in records:
        by[r["route"]].append(r)

    def acc(rs):
        return sum(int(r["correct"]) for r in rs) / max(1, len(rs))

    summary = {
        "task": "ReaderPlus Independent-1024 full system (C-ReaderPlus-1024) on paired-math v2",
        "data": str(data_path),
        "count": len(records),
        "fast_count": len(by["fast"]),
        "slow_count": len(by["slow"]),
        "correct": sum(int(r["correct"]) for r in records),
        "accuracy": acc(records),
        "fast_correct": sum(int(r["correct"]) for r in by["fast"]),
        "fast_accuracy": acc(by["fast"]),
        "slow_correct": sum(int(r["correct"]) for r in by["slow"]),
        "slow_accuracy": acc(by["slow"]),
        "fallback_called": sum(int(r["fallback_called"]) for r in records),
        "fallback_applied": sum(int(r["fallback_applied"]) for r in records),
        "native_generated_tokens": sum(r["native_generated_tokens"] for r in records),
        "native_input_tokens": sum(r["native_input_tokens"] for r in records),
        "seconds": round(sum(r["seconds"] for r in records), 3),
        "config": {
            "fast_threshold": args.fast,
            "conflict_threshold": args.conflict,
            "analysis_max_tokens": args.analysis_tokens,
            "solution_max_tokens": args.solution_tokens,
            "mode": "independent",
        },
        "records": records,
    }
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "count",
                    "fast_count",
                    "slow_count",
                    "correct",
                    "accuracy",
                    "fast_correct",
                    "fast_accuracy",
                    "slow_correct",
                    "slow_accuracy",
                    "fallback_called",
                    "fallback_applied",
                    "native_generated_tokens",
                    "native_input_tokens",
                    "seconds",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print("wrote", out_json)


if __name__ == "__main__":
    main()
