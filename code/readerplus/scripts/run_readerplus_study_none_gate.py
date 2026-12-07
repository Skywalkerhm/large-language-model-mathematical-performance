from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

from readerplus import ReaderV3  # noqa: E402


DATA = (
    ROOT
    / "data"
    / "independent"
    / "olympiadbench"
    / "study_v1"
    / "DEV40_CANDIDATES.jsonl"
)
REPORTS = ROOT / "reports"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--tag", default="NONE_GATE_SMOKE")
    args = parser.parse_args()
    rows = read_jsonl(DATA)[: args.limit]
    reader = ReaderV3()
    records = []
    for row in rows:
        standard = row["conditions"]["standard"]
        no_answer = row["conditions"]["no_answer"]
        for label, candidates in (
            (1, standard["candidates"]),
            (0, no_answer["candidates"][:4]),
        ):
            started = time.perf_counter()
            decision = reader.score(
                row["question"], [item["latex"] for item in candidates]
            )
            records.append(
                {
                    "id": row["id"],
                    "label": label,
                    "condition": "has_correct_option" if label else "no_correct_option",
                    "max_probability": decision.confidence,
                    "margin": decision.margin,
                    "probabilities": decision.probabilities,
                    "seconds": round(time.perf_counter() - started, 4),
                }
            )
            print(
                json.dumps(
                    {
                        "id": row["id"],
                        "label": label,
                        "max_probability": round(decision.confidence, 4),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )

    positives = [record for record in records if record["label"] == 1]
    negatives = [record for record in records if record["label"] == 0]
    wins = 0
    for positive in positives:
        for negative in negatives:
            wins += int(positive["max_probability"] > negative["max_probability"])
            wins += 0.5 * int(
                positive["max_probability"] == negative["max_probability"]
            )
    auc = wins / (len(positives) * len(negatives))
    threshold_table = []
    for threshold in [value / 100 for value in range(0, 101, 5)]:
        tp = sum(
            int(record["max_probability"] >= threshold)
            for record in positives
        )
        tn = sum(
            int(record["max_probability"] < threshold)
            for record in negatives
        )
        balanced = (tp / len(positives) + tn / len(negatives)) / 2
        threshold_table.append(
            {
                "threshold": threshold,
                "has_correct_option_kept": tp,
                "no_correct_option_abstained": tn,
                "balanced_accuracy": round(balanced, 4),
            }
        )
    threshold_table.sort(
        key=lambda item: item["balanced_accuracy"], reverse=True
    )
    summary = {
        "count": len(rows),
        "records": len(records),
        "auc": round(auc, 4),
        "best_thresholds": threshold_table[:5],
    }
    output = {
        "date": "2026-10-27",
        "task": "Reader no-correct-option gate",
        "summary": summary,
        "records": records,
    }
    out = REPORTS / f"READERPLUS_STUDY_V1_{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
