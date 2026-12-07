from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def main() -> None:
    records = records_from(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json")
    thresholds = [0.0, 0.1, 0.2, 0.3, 0.35, 0.40]
    rows = []
    for t in thresholds:
        correct = 0
        fast_n = 0
        for r in records:
            conf = r["reader_no"]["confidence"]
            gold = r["gold_index"]
            if conf >= t:
                final = r["reader_no"]["answer_index"]
                fast_n += 1
            else:
                final = r["final_index"]
            correct += int(final == gold)
        rows.append({
            "threshold": t,
            "fast_count": fast_n,
            "slow_count": len(records) - fast_n,
            "correct": correct,
            "accuracy": round(correct / len(records) * 100, 2),
        })
    notes = (
        "Offline recomputation is exact for thresholds <= 0.40 because every "
        "question below 0.40 has an actual slow-path outcome in the record. "
        "Thresholds above 0.40 require the force-slow run (P2-5a)."
    )
    (OUT / "THRESHOLD_SWEEP_LOW_DEV200.json").write_text(
        json.dumps({"note": notes, "sweep": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"note": notes, "sweep": rows}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
