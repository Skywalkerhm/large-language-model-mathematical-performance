from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import (NativeGenerator, RationalePRMVerifier, RationaleReaderPlusPipeline,
                        ReaderPlusController, ReaderV3)
from readerplus.config import QUESTIONS, OUTPUT_DIR


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=16)
    ap.add_argument("--samples", type=int, default=4)
    ap.add_argument("--confidence-threshold", type=float, default=0.60)
    ap.add_argument("--margin-threshold", type=float, default=0.10)
    ap.add_argument("--alpha", type=float, default=0.90)
    ap.add_argument("--prm-checkpoint", type=str, default="")
    ap.add_argument("--output", type=str, default="")
    args = ap.parse_args()
    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    if args.limit:
        rows = rows[:args.limit]
    reader = ReaderV3()
    generator = NativeGenerator()
    prm = RationalePRMVerifier(args.prm_checkpoint or None)
    controller = ReaderPlusController(confidence_threshold=args.confidence_threshold,
                                       margin_threshold=args.margin_threshold, alpha=args.alpha)
    pipe = RationaleReaderPlusPipeline(reader, generator, prm, controller, samples=args.samples)
    records = []
    started = time.perf_counter()
    for i, row in enumerate(rows, 1):
        r = pipe.run(row["id"], row["question"], row["candidates"])
        gold = int(row["gold_index"])
        records.append({
            "id": row["id"], "subject": row.get("subject", ""), "gold_index": gold,
            "route": r.route, "reader_answer": r.reader_answer, "reader_correct": r.reader_answer == gold,
            "final_answer": r.final_answer, "final_correct": r.final_answer == gold,
            "reader_confidence": round(r.reader_confidence, 6),
            "reader_margin": round(r.reader_margin, 6),
            "native_vote_counts": r.native_vote_counts,
            "final_probabilities": [round(x, 6) for x in r.final_probabilities],
        })
        if i % 4 == 0 or i == len(rows):
            print(json.dumps({"progress": i, "total": len(rows),
                              "reader_acc": round(sum(int(x["reader_correct"]) for x in records)/len(records), 4),
                              "final_acc": round(sum(int(x["final_correct"]) for x in records)/len(records), 4)}), flush=True)
    elapsed = time.perf_counter() - started
    by_route = defaultdict(list)
    for r in records:
        by_route[r["route"]].append(r)
    summary = {
        "count": len(records),
        "reader_correct": sum(int(r["reader_correct"]) for r in records),
        "reader_accuracy": sum(int(r["reader_correct"]) for r in records) / len(records),
        "final_correct": sum(int(r["final_correct"]) for r in records),
        "final_accuracy": sum(int(r["final_correct"]) for r in records) / len(records),
        "route_counts": {k: len(v) for k, v in by_route.items()},
        "route_final_accuracy": {k: sum(int(r["final_correct"]) for r in v) / len(v) for k, v in by_route.items()},
        "route_reader_accuracy": {k: sum(int(r["reader_correct"]) for r in v) / len(v) for k, v in by_route.items()},
        "seconds": round(elapsed, 3),
        "native_generated_tokens": generator.last_generated_tokens,
        "config": {"samples": args.samples, "alpha": args.alpha, "prm_checkpoint": args.prm_checkpoint,
                   "confidence_threshold": args.confidence_threshold,
                   "margin_threshold": args.margin_threshold},
        "records": records,
        "note": "ReaderPlus v1 pilot: Reader fast path + Native rationales + rationale-level PRM; no external tools; gold used only for evaluation.",
    }
    out = Path(args.output) if args.output else OUTPUT_DIR / "READERPLUS_PRM_PILOT.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("count", "reader_accuracy", "final_accuracy", "route_counts", "route_final_accuracy", "seconds", "native_generated_tokens")}, ensure_ascii=False, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
