from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> None:
    routed = read_jsonl(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.jsonl")
    force = read_jsonl(REPORTS / "READERPLUS_200_FORCE_SLOW.jsonl")
    force_by_id = {r["id"]: r for r in force}
    thresholds = [0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    rows = []
    for t in thresholds:
        correct = 0
        fast_n = 0
        for r in routed:
            conf = r["reader_no"]["confidence"]
            gold = r["gold_index"]
            if conf >= t:
                final = r["reader_no"]["answer_index"]
                fast_n += 1
            else:
                final = force_by_id[r["id"]]["final_index"]
            correct += int(final == gold)
        rows.append({
            "threshold": t,
            "fast_count": fast_n,
            "slow_count": len(routed) - fast_n,
            "correct": correct,
            "accuracy": round(correct / len(routed) * 100, 2),
        })
    (OUT / "THRESHOLD_SWEEP_FULL_DEV200.json").write_text(
        json.dumps({"sweep": rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
