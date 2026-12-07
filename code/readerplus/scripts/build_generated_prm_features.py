from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.rationale_features import RationaleEncoder
from readerplus.runtime import get_native

SOURCE = ROOT / "data/generated_rationales_v1.jsonl"
OUT = ROOT / "data/features/rationale_prm_v2_generated_4b.pt"


def main() -> None:
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines() if line]
    native = get_native()
    enc = RationaleEncoder(native.model, native.tokenizer, max_tokens=4096)
    cand = []; rat = []; labels = []; splits = []; ids = []; subjects = []
    started = time.perf_counter()
    for i, row in enumerate(rows, 1):
        f = enc.encode(row["question"], row["candidate"], row["rationale"])
        cand.append(f.candidate); rat.append(f.rationale)
        labels.append(row["label"])
        # All generated rows are from the train source; create an ID-level holdout.
        h = int(__import__("hashlib").sha256((row["id"] + ":gen-prm-split").encode()).hexdigest()[:8], 16)
        splits.append("validation" if h % 5 == 0 else "train")
        ids.append(row["id"]); subjects.append(row["subject"])
        if i % 64 == 0 or i == len(rows):
            print(json.dumps({"progress": i, "total": len(rows), "seconds": round(time.perf_counter()-started, 1)}), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"candidate": torch.stack(cand), "rationale": torch.stack(rat),
                "labels": torch.tensor(labels, dtype=torch.float32), "splits": splits,
                "ids": ids, "subjects": subjects,
                "seconds": round(time.perf_counter()-started, 1)}, OUT)
    print(json.dumps({"wrote": str(OUT), "shape": list(torch.stack(cand).shape),
                      "positive": int(sum(labels)), "total": len(labels)}), flush=True)


if __name__ == "__main__":
    main()
