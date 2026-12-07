from __future__ import annotations

import copy
import json
import random
import sys
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DATA = ROOT / "data/features/rationale_prm_v1_4b.pt"
CKPT = ROOT / "checkpoints/rationale_prm_v1_4b.pt"
REPORT = ROOT / "reports/RATIONALE_PRM_V1_TRAIN.json"
SEED = 31


class RationalePRM(nn.Module):
    def __init__(self, dim: int = 2560, hidden: int = 256) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.LayerNorm(dim * 4), nn.Linear(dim * 4, hidden), nn.GELU(), nn.Dropout(0.1),
            nn.Linear(hidden, 64), nn.GELU(), nn.Dropout(0.1), nn.Linear(64, 1))

    def forward(self, candidate: torch.Tensor, rationale: torch.Tensor) -> torch.Tensor:
        x = torch.cat((candidate, rationale, (candidate - rationale).abs(), candidate * rationale), dim=-1)
        return self.net(x).squeeze(-1)


def batch(data, idx):
    return {k: (v[idx] if torch.is_tensor(v) else [v[i] for i in idx]) for k, v in data.items()}


def auc(labels, scores):
    pairs = sorted(zip(scores, labels), key=lambda x: x[0], reverse=True)
    pos = sum(labels); neg = len(labels) - pos
    if pos == 0 or neg == 0: return 0.5
    rank = 0.0; seen_pos = 0
    for i, (_, y) in enumerate(pairs):
        if y == 1: seen_pos += 1
        else: rank += seen_pos
    return rank / (pos * neg)


@torch.inference_mode()
def evaluate(model, data):
    model.eval()
    logits = model(data["candidate"], data["rationale"])
    probs = torch.sigmoid(logits)
    pred = (probs >= 0.5).float()
    labels = data["labels"]
    acc = (pred == labels).float().mean().item()
    by_kind = {}
    for kind in set(data["kinds"]):
        idx = [i for i, k in enumerate(data["kinds"]) if k == kind]
        if idx:
            ii = torch.tensor(idx)
            by_kind[kind] = {"count": len(idx), "accuracy": float((pred[ii] == labels[ii]).float().mean())}
    return {"count": len(labels), "accuracy": acc, "auc": auc(labels.tolist(), probs.tolist()),
            "bce": float(F.binary_cross_entropy_with_logits(logits, labels)),
            "positive_mean": float(probs[labels == 1].mean()) if (labels == 1).any() else None,
            "negative_mean": float(probs[labels == 0].mean()) if (labels == 0).any() else None,
            "by_kind": by_kind}


def main():
    torch.set_num_threads(4); random.seed(SEED); torch.manual_seed(SEED)
    state = torch.load(DATA, map_location="cpu", weights_only=False)
    data = {"candidate": state["candidate"].float(), "rationale": state["rationale"].float(),
            "labels": state["labels"].float(), "kinds": state["negative_kinds"]}
    tr = [i for i, s in enumerate(state["splits"]) if s == "train"]
    va = [i for i, s in enumerate(state["splits"]) if s == "validation"]
    train = batch(data, tr); val = batch(data, va)
    model = RationalePRM(2560, 256)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=0.01)
    best = None; best_bce = float("inf"); best_epoch = 0; wait = 0; curve = []
    for epoch in range(1, 31):
        model.train(); order = tr.copy(); random.shuffle(order)
        for s in range(0, len(order), 32):
            b = batch(data, order[s:s+32])
            logits = model(b["candidate"], b["rationale"])
            loss = F.binary_cross_entropy_with_logits(logits, b["labels"])
            opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
        ev = evaluate(model, val)
        curve.append({"epoch": epoch, **ev})
        print(json.dumps({"epoch": epoch, "accuracy": round(ev["accuracy"], 4),
                          "auc": round(ev["auc"], 4), "bce": round(ev["bce"], 4)}), flush=True)
        if ev["bce"] < best_bce - 1e-4:
            best_bce = ev["bce"]; best_epoch = epoch; best = copy.deepcopy(model.state_dict()); wait = 0
        else:
            wait += 1
        if wait >= 8: break
    model.load_state_dict(best); model.eval()
    val_eval = evaluate(model, val); train_eval = evaluate(model, train)
    CKPT.parent.mkdir(parents=True, exist_ok=True); REPORT.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "feature_dim": 2560, "hidden": 256,
                "seed": SEED, "selected_epoch": best_epoch}, CKPT)
    report = {"selected_epoch": best_epoch, "train": train_eval, "validation": val_eval,
              "curve": curve, "checkpoint": str(CKPT.relative_to(ROOT)).replace("\\", "/"),
              "training_samples": len(tr), "validation_samples": len(va),
              "note": "Rationale-level PRM; positive = gold candidate + official solution; negatives = hard wrong candidate or wrong rationale. No external tools."}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"validation": val_eval, "train_accuracy": train_eval["accuracy"]}, ensure_ascii=False, indent=2))
    print("wrote", REPORT)


if __name__ == "__main__":
    main()
