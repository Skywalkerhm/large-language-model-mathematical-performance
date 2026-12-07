from __future__ import annotations

import json
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import ReaderV3  # noqa: E402


DATA = ROOT / "data" / "paired_math_v2" / "DEV200.jsonl"
OUT = ROOT / "reports" / "audit" / "C4_READER_DEV200.jsonl"
OUT_JSON = ROOT / "reports" / "audit" / "C4_READER_DEV200.json"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> None:
    rows = read_jsonl(DATA)
    done = {}
    if OUT.exists():
        for r in read_jsonl(OUT):
            done[r["id"]] = r
    pending = [r for r in rows if r["id"] not in done]
    reader = ReaderV3()
    sink = OUT.open("a", encoding="utf-8")
    started = time.perf_counter()
    for i, row in enumerate(pending, 1):
        decision = reader.score(row["question"], row["candidates"])
        rec = {
            "id": row["id"],
            "subject": row["subject"],
            "gold_index": row["gold_index"],
            "prediction": decision.answer_index,
            "correct": decision.answer_index == row["gold_index"],
            "probabilities": decision.probabilities,
            "confidence": decision.confidence,
            "margin": decision.margin,
        }
        sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
        sink.flush()
        done[row["id"]] = rec
        if i % 20 == 0:
            print(json.dumps({"progress": i, "total": len(pending),
                              "elapsed_s": round(time.perf_counter() - started, 1)}), flush=True)
    sink.close()
    records = [done[r["id"]] for r in rows if r["id"] in done]
    n = len(records)
    summary = {
        "count": n,
        "correct": sum(int(r["correct"]) for r in records),
        "accuracy": round(sum(int(r["correct"]) for r in records) / n * 100, 2),
        "orders": "four cyclic orders aggregated by candidate identity",
    }
    OUT_JSON.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
