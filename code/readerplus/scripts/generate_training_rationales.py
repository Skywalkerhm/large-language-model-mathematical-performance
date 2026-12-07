from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator
from readerplus.config import SEMSTATE

SOURCE = SEMSTATE / "data/normalized/math_answer_reader_v1.jsonl"
OUT = ROOT / "data/generated_rationales_v1.jsonl"
TRAIN_LIMIT = 200
VAL_LIMIT = 32
SAMPLES = 3


def main() -> None:
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines() if line]
    train = [r for r in rows if r["split"] == "train"]
    val = [r for r in rows if r["split"] == "validation"]
    train.sort(key=lambda r: hashlib.sha256((r["id"] + ":gen-prm").encode()).hexdigest())
    val.sort(key=lambda r: hashlib.sha256((r["id"] + ":gen-prm-val").encode()).hexdigest())
    selected = train[:TRAIN_LIMIT] + val[:VAL_LIMIT]
    gen = NativeGenerator()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    positive = 0
    started = time.perf_counter()
    with OUT.open("w", encoding="utf-8") as stream:
        for qi, row in enumerate(selected, 1):
            samples = gen.generate_rationales(row["question"], row["candidates"], samples=SAMPLES,
                                              max_new_tokens=96, temperature=0.7)
            gold = int(row["gold_index"])
            for sample in samples:
                if sample.answer_index is None:
                    continue
                label = int(sample.answer_index == gold)
                total += 1
                positive += label
                stream.write(json.dumps({
                    "id": row["id"], "subject": row["subject"], "split": row["split"],
                    "question": row["question"], "candidate": row["candidates"][sample.answer_index],
                    "answer_index": sample.answer_index, "gold_index": gold,
                    "label": label, "rationale": sample.rationale,
                }, ensure_ascii=False) + "\n")
                stream.flush()
            if qi % 8 == 0 or qi == len(selected):
                print(json.dumps({"progress": qi, "total": len(selected), "samples": total,
                                  "positive": positive, "seconds": round(time.perf_counter()-started, 1)}), flush=True)
    print(json.dumps({"wrote": str(OUT), "samples": total, "positive": positive}), flush=True)


if __name__ == "__main__":
    main()
