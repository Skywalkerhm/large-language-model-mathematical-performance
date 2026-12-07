from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.config import SEMSTATE
from readerplus.rationale_features import RationaleEncoder
from readerplus.runtime import get_native
from src.set_math_reader import SetMathReader

FEATURES = SEMSTATE / "data/features/math_answer_reader_v1_4b.pt"
SOURCE = SEMSTATE / "data/normalized/math_answer_reader_v1.jsonl"
FULL = SEMSTATE / "data/normalized/hendrycks_math_train.jsonl"
V3 = SEMSTATE / "checkpoints/set_math_reader_v3_4b.pt"
OUT = ROOT / "data/features/rationale_prm_v1_4b.pt"
TRAIN_LIMIT = 1500


def main() -> None:
    torch.set_num_threads(4)
    state = torch.load(FEATURES, map_location="cpu", weights_only=False)
    source = {r["id"]: r for r in (json.loads(l) for l in SOURCE.read_text(encoding="utf-8").splitlines() if l)}
    full = {r["id"]: r for r in (json.loads(l) for l in FULL.read_text(encoding="utf-8").splitlines() if l)}
    rows = [source[i] for i in state["selected_ids"] if i in source and i in full]
    train = [r for r in rows if r["split"] == "train"]
    val = [r for r in rows if r["split"] == "validation"]
    train.sort(key=lambda r: hashlib.sha256((r["id"] + ":prm").encode()).hexdigest())
    selected = train[:TRAIN_LIMIT] + val
    # v3 hard negatives on selected rows.
    q = torch.stack([state["features"][r["id"]]["visible_question"] for r in selected]).float()
    c = torch.stack([state["features"][r["id"]]["visible_candidates"] for r in selected]).float()
    gold = torch.tensor([state["features"][r["id"]]["gold_index"] for r in selected], dtype=torch.long)
    ck = torch.load(V3, map_location="cpu", weights_only=True)
    model = SetMathReader(ck["feature_dim"], ck["width"], layers=2, heads=4, dropout=0.1)
    model.load_state_dict(ck["state_dict"]); model.eval()
    logits = []
    with torch.inference_mode():
        for s in range(0, len(selected), 64):
            logits.append(model(q[s:s+64], q[s:s+64], c[s:s+64],
                                torch.ones(min(64, len(selected)-s), 4, dtype=torch.bool)).logits)
    logits = torch.cat(logits)
    masked = logits.clone(); masked.scatter_(1, gold[:, None], float("-inf"))
    hard = masked.argmax(1).tolist()
    # Wrong rationale pool by subject.
    by_subject = {}
    for r in rows:
        by_subject.setdefault(r["subject"], []).append(r)
    samples = []
    for i, r in enumerate(selected):
        sol = full[r["id"]]["solution"]
        g = int(r["gold_index"]); h = int(hard[i])
        samples.append({"id": r["id"], "subject": r["subject"], "split": r["split"],
                        "candidate": r["candidates"][g], "rationale": sol, "label": 1,
                        "negative_kind": "positive"})
        if h != g:
            samples.append({"id": r["id"], "subject": r["subject"], "split": r["split"],
                            "candidate": r["candidates"][h], "rationale": sol, "label": 0,
                            "negative_kind": "wrong_candidate"})
        pool = [x for x in by_subject.get(r["subject"], []) if x["id"] != r["id"] and x["id"] in full]
        if pool:
            k = int(hashlib.sha256((r["id"] + ":wrong-rationale").encode()).hexdigest()[:8], 16) % len(pool)
            samples.append({"id": r["id"], "subject": r["subject"], "split": r["split"],
                            "candidate": r["candidates"][g], "rationale": full[pool[k]["id"]]["solution"],
                            "label": 0, "negative_kind": "wrong_rationale"})
    print(json.dumps({"selected_rows": len(selected), "samples": len(samples),
                      "train": sum(1 for x in samples if x["split"] == "train"),
                      "validation": sum(1 for x in samples if x["split"] == "validation")}), flush=True)
    native = get_native()
    enc = RationaleEncoder(native.model, native.tokenizer, max_tokens=4096)
    cand_vecs = []; rat_vecs = []; labels = []; splits = []; ids = []; subjects = []; kinds = []
    started = time.perf_counter()
    for i, s in enumerate(samples, 1):
        f = enc.encode(full[s["id"]]["problem"], s["candidate"], s["rationale"])
        cand_vecs.append(f.candidate); rat_vecs.append(f.rationale)
        labels.append(s["label"]); splits.append(s["split"]); ids.append(s["id"])
        subjects.append(s["subject"]); kinds.append(s["negative_kind"])
        if i % 64 == 0 or i == len(samples):
            print(json.dumps({"progress": i, "total": len(samples), "seconds": round(time.perf_counter()-started, 1)}), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"candidate": torch.stack(cand_vecs), "rationale": torch.stack(rat_vecs),
                "labels": torch.tensor(labels, dtype=torch.float32), "splits": splits,
                "ids": ids, "subjects": subjects, "negative_kinds": kinds,
                "seconds": round(time.perf_counter()-started, 1)}, OUT)
    print(json.dumps({"wrote": str(OUT), "shape": list(torch.stack(cand_vecs).shape)}), flush=True)


if __name__ == "__main__":
    main()
