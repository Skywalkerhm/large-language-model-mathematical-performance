# -*- coding: utf-8 -*-
"""Evaluate the trained latent-reasoning judgment base on the held-out questions."""
from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from train import JudgmentModel, split_questions  # noqa: E402

DATA = ROOT / "data"
MODEL = ROOT / "model"
REPORTS = ROOT / "reports"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
SEED = 2026103104


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def bootstrap_ci(values, reps=10000):
    rng = random.Random(SEED)
    n = len(values)
    means = []
    for _ in range(reps):
        s = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(s) / n)
    means.sort()
    return round(means[249] * 100, 2), round(means[9749] * 100, 2)


def main():
    data = torch.load(DATA / "hidden_states.pt", weights_only=True)
    hidden = data["hidden"].float().to(DEVICE)
    index = rj(DATA / "index.jsonl")
    y = torch.tensor([r["label"] for r in index], dtype=torch.long).to(DEVICE)
    _, val_q = split_questions(index)
    val_idx = [i for i, r in enumerate(index) if r["question_id"] in val_q]
    h_val, y_val = hidden[val_idx], y[val_idx]

    results = {}
    correct_by_k = {}
    for path in sorted(MODEL.glob("latent_k*.pt")):
        ckpt = torch.load(path, map_location=DEVICE, weights_only=True)
        cfg = ckpt["config"]
        model = JudgmentModel(hidden.shape[1], cfg["hidden"], cfg["slots"], cfg["layers"],
                              cfg["dropout"], cfg["n_options"]).to(DEVICE)
        model.load_state_dict(ckpt["state_dict"])
        model.rounds = ckpt["k"]
        model.eval()
        with torch.no_grad():
            pred = model(h_val).argmax(-1)
        correct = (pred == y_val).int().cpu().tolist()
        correct_by_k[ckpt["k"]] = correct
        acc = sum(correct) / len(correct)
        results[ckpt["k"]] = {"accuracy_pct": round(acc * 100, 2),
                              "ci95_pct": list(bootstrap_ci(correct)),
                              "n": len(correct)}
    base = correct_by_k.get(0)
    if base is not None:
        for k, correct in correct_by_k.items():
            if k == 0:
                continue
            diffs = [a - b for a, b in zip(correct, base)]
            results[k]["delta_vs_k0_pp"] = round(sum(diffs) / len(diffs) * 100, 2)
            results[k]["delta_ci95_pp"] = list(bootstrap_ci(diffs))

    out = {"n_val": len(val_idx), "results": results}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "evaluation.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
