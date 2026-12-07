from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator, ReaderPlusController, ReaderPlusPipeline, ReaderV3
from readerplus.config import QUESTIONS, OUTPUT_DIR


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--samples-per-order", type=int, default=2)
    ap.add_argument("--confidence-threshold", type=float, default=0.60)
    ap.add_argument("--margin-threshold", type=float, default=0.10)
    ap.add_argument("--alpha", type=float, default=0.9)
    ap.add_argument("--output", type=str, default="")
    args = ap.parse_args()

    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    if args.limit:
        rows = rows[:args.limit]

    reader = ReaderV3()
    generator = NativeGenerator(samples_per_order=args.samples_per_order)
    controller = ReaderPlusController(
        confidence_threshold=args.confidence_threshold,
        margin_threshold=args.margin_threshold,
        alpha=args.alpha,
    )
    pipeline = ReaderPlusPipeline(reader, generator, controller)

    records = []
    route_counts = defaultdict(int)
    route_correct = defaultdict(int)
    route_total = defaultdict(int)
    total_input_tokens = 0
    total_generated_tokens = 0
    started = time.perf_counter()

    for i, row in enumerate(rows, 1):
        result = pipeline.run(row["id"], row["question"], row["candidates"])
        result.correct = result.final_answer == int(row["gold_index"])
        route_counts[result.route] += 1
        route_total[result.route] += 1
        route_correct[result.route] += int(result.correct)
        total_input_tokens += generator.last_input_tokens
        total_generated_tokens += generator.last_generated_tokens
        records.append({
            "id": row["id"], "subject": row.get("subject", ""),
            "gold_index": int(row["gold_index"]),
            "route": result.route,
            "reader_answer": result.reader_answer,
            "reader_confidence": round(result.reader_confidence, 6),
            "reader_margin": round(result.reader_margin, 6),
            "final_answer": result.final_answer,
            "correct": result.correct,
            "native_vote_counts": result.native_vote_counts,
            "final_probabilities": [round(x, 6) for x in result.final_probabilities],
        })
        if i % 8 == 0 or i == len(rows):
            print(json.dumps({"progress": i, "total": len(rows),
                              "accuracy": round(sum(int(r["correct"]) for r in records) / len(records), 4)}), flush=True)

    elapsed = time.perf_counter() - started
    correct = sum(int(r["correct"]) for r in records)
    summary = {
        "count": len(records), "correct": correct, "accuracy": correct / len(records),
        "route_counts": dict(route_counts),
        "route_accuracy": {k: (route_correct[k] / route_total[k] if route_total[k] else 0.0) for k in route_total},
        "seconds": round(elapsed, 3), "seconds_per_task": round(elapsed / len(records), 4),
        "native_input_tokens": total_input_tokens,
        "native_generated_tokens": total_generated_tokens,
        "config": {
            "samples_per_order": args.samples_per_order,
            "confidence_threshold": args.confidence_threshold,
            "margin_threshold": args.margin_threshold,
            "alpha": args.alpha,
        },
        "records": records,
        "note": "ReaderPlus v0: ReaderV3 fast path + 4B Native K-sample slow path; no external tools; test labels only used for evaluation.",
    }
    out = Path(args.output) if args.output else OUTPUT_DIR / "READERPLUS_V0_SMOKE.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("count", "correct", "accuracy", "route_counts", "route_accuracy", "seconds", "native_generated_tokens")}, ensure_ascii=False, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
