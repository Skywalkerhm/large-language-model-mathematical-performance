# -*- coding: utf-8 -*-
"""Train the latent-reasoning judgment base on frozen-4B hidden states.

Compares a direct readout (k=0) with k rounds of structure-to-structure
reasoning in the hidden space before the judgment head.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODEL = ROOT / "model"
REPORTS = ROOT / "reports"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


class Block(nn.Module):
    def __init__(self, d, dropout):
        super().__init__()
        self.norm1 = nn.LayerNorm(d)
        self.attn = nn.MultiheadAttention(d, 4, batch_first=True, dropout=dropout)
        self.norm2 = nn.LayerNorm(d)
        self.ff = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Dropout(dropout), nn.Linear(4 * d, d))
        self.drop = nn.Dropout(dropout)

    def forward(self, x):
        a, _ = self.attn(self.norm1(x), self.norm1(x), self.norm1(x), need_weights=False)
        x = x + self.drop(a)
        x = x + self.drop(self.ff(self.norm2(x)))
        return x


class LatentReasoner(nn.Module):
    def __init__(self, d_in, d, slots, layers, dropout):
        super().__init__()
        self.slots = slots
        self.slot_proj = nn.Linear(d_in, slots * d)
        self.slot_emb = nn.Parameter(torch.zeros(1, slots, d))
        self.blocks = nn.ModuleList([Block(d, dropout) for _ in range(layers)])
        self.out_proj = nn.Linear(d, d_in)

    def forward(self, h, rounds):
        if rounds <= 0:
            return h
        b = h.shape[0]
        x = self.slot_proj(h).view(b, self.slots, -1) + self.slot_emb
        for _ in range(rounds):
            for block in self.blocks:
                x = block(x)
        return self.out_proj(x.mean(dim=1))


class JudgmentModel(nn.Module):
    def __init__(self, d_in, d, slots, layers, dropout, n_options):
        super().__init__()
        self.reasoner = LatentReasoner(d_in, d, slots, layers, dropout)
        self.head = nn.Linear(d_in, n_options)
        self.rounds = 0

    def forward(self, h):
        return self.head(self.reasoner(h, self.rounds))


def split_questions(index, seed=20261115, val_frac=0.25):
    by_subject = {}
    for row in index:
        by_subject.setdefault(row["subject"], set()).add(row["question_id"])
    rng = random.Random(seed)
    train, val = set(), set()
    for subject, qids in by_subject.items():
        qids = sorted(qids)
        rng.shuffle(qids)
        n_val = max(1, round(len(qids) * val_frac))
        val.update(qids[:n_val])
        train.update(qids[n_val:])
    return train, val


def evaluate(model, h, y, rounds):
    model.rounds = rounds
    model.eval()
    with torch.no_grad():
        logits = model(h)
        acc = (logits.argmax(-1) == y).float().mean().item()
    return acc


def train_one(k, h_train, y_train, h_val, y_val, args, seed):
    torch.manual_seed(seed)
    random.seed(seed)
    model = JudgmentModel(h_train.shape[1], args.hidden, args.slots, args.layers, args.dropout, args.n_options).to(DEVICE)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    loss_fn = nn.CrossEntropyLoss()
    best = (-1.0, None, -1)
    stale = 0
    for epoch in range(1, args.epochs + 1):
        model.rounds = k
        model.train()
        perm = torch.randperm(len(h_train))
        total = 0.0
        for start in range(0, len(perm), args.batch_size):
            idx = perm[start:start + args.batch_size]
            logits = model(h_train[idx])
            loss = loss_fn(logits, y_train[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        val_acc = evaluate(model, h_val, y_val, k)
        if val_acc > best[0]:
            best = (val_acc, {key: v.detach().cpu().clone() for key, v in model.state_dict().items()}, epoch)
            stale = 0
        else:
            stale += 1
        if stale >= args.patience:
            break
    model.load_state_dict(best[1])
    model.eval()
    return model, {"k": k, "val_accuracy": round(best[0] * 100, 2), "best_epoch": best[2],
                   "train_accuracy": round(evaluate(model, h_train, y_train, k) * 100, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--slots", type=int, default=8)
    ap.add_argument("--layers", type=int, default=2)
    ap.add_argument("--dropout", type=float, default=0.2)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--epochs", type=int, default=200)
    ap.add_argument("--patience", type=int, default=25)
    ap.add_argument("--rounds", default="0,1,2,3,4,6")
    ap.add_argument("--seeds", default="17,31,47")
    ap.add_argument("--n-options", type=int, default=4)
    args = ap.parse_args()
    rounds = [int(x) for x in args.rounds.split(",") if x.strip()]
    seeds = [int(x) for x in args.seeds.split(",") if x.strip()]

    data = torch.load(DATA / "hidden_states.pt", weights_only=True)
    hidden = data["hidden"].float()
    index = rj(DATA / "index.jsonl")
    y = torch.tensor([r["label"] for r in index], dtype=torch.long)
    train_q, val_q = split_questions(index)
    train_idx = [i for i, r in enumerate(index) if r["question_id"] in train_q]
    val_idx = [i for i, r in enumerate(index) if r["question_id"] in val_q]
    h_train, y_train = hidden[train_idx].to(DEVICE), y[train_idx].to(DEVICE)
    h_val, y_val = hidden[val_idx].to(DEVICE), y[val_idx].to(DEVICE)
    print(json.dumps({"examples": len(index), "train_examples": len(train_idx), "val_examples": len(val_idx),
                      "train_questions": len(train_q), "val_questions": len(val_q),
                      "hidden_size": hidden.shape[1]}, ensure_ascii=False), flush=True)

    MODEL.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    results = []
    for k in rounds:
        accs = []
        best = None
        for seed in seeds:
            model, res = train_one(k, h_train, y_train, h_val, y_val, args, seed)
            accs.append(res["val_accuracy"])
            if best is None or res["val_accuracy"] >= best[1]["val_accuracy"]:
                best = (model, res)
        model, res = best
        res.update({"seeds": seeds, "val_accuracy_mean": round(sum(accs) / len(accs), 2),
                    "val_accuracy_sd": round(float(torch.tensor(accs).std(unbiased=False)), 2),
                    "config": vars(args)})
        results.append(res)
        torch.save({"state_dict": model.state_dict(), "config": vars(args), "k": k}, MODEL / f"latent_k{k}.pt")
        print(json.dumps({"k": k, "val_acc": res["val_accuracy"], "mean": res["val_accuracy_mean"],
                          "sd": res["val_accuracy_sd"], "epoch": res["best_epoch"]}, ensure_ascii=False), flush=True)

    (REPORTS / "train_results.json").write_text(
        json.dumps({"results": results, "split": {"train_questions": len(train_q), "val_questions": len(val_q)}},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved", REPORTS / "train_results.json")


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
