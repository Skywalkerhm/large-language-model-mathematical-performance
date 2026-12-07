from __future__ import annotations

import copy
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.verifier import RationalePRMModel

DATA = ROOT / "data/features/rationale_prm_v3_candidate_conditioned_4b.pt"
CKPT = ROOT / "checkpoints/rationale_prm_v3_candidate_conditioned_4b.pt"
REPORT = ROOT / "reports/RATIONALE_PRM_V3_CANDIDATE_CONDITIONED_TRAIN.json"
SEED = 31


def batch(data, idx):
    return {k: (v[idx] if torch.is_tensor(v) else [v[i] for i in idx]) for k, v in data.items()}


def auc(labels, scores):
    pairs = sorted(zip(scores, labels), key=lambda x: x[0], reverse=True)
    pos = sum(labels); neg = len(labels) - pos
    if pos == 0 or neg == 0: return 0.5
    rank = 0.0; seen_pos = 0
    for _, y in pairs:
        if y == 1: seen_pos += 1
        else: rank += seen_pos
    return rank / (pos * neg)


@torch.inference_mode()
def evaluate(model, data):
    model.eval()
    logits = model(data["candidate"], data["rationale"])
    probs = torch.sigmoid(logits)
    labels = data["labels"]
    pred = (probs >= 0.5).float()
    return {"count": len(labels), "accuracy": float((pred == labels).float().mean()),
            "auc": auc(labels.tolist(), probs.tolist()),
            "bce": float(F.binary_cross_entropy_with_logits(logits, labels)),
            "positive_mean": float(probs[labels == 1].mean()) if (labels == 1).any() else None,
            "negative_mean": float(probs[labels == 0].mean()) if (labels == 0).any() else None,
            "probs": probs.tolist()}


def group_metrics(state, probs, indices):
    groups = defaultdict(list)
    for pos, i in enumerate(indices):
        groups[state["ids"][i]].append(pos)
    prm_correct = 0; verdict_correct = 0
    for qid, positions in groups.items():
        best_pos = max(positions, key=lambda p: probs[p])
        best_i = indices[best_pos]
        prm_correct += int(state["labels"][best_i].item() == 1.0)
        correct = [p for p in positions if state["verdicts"][indices[p]] == "CORRECT"]
        vpos = max(correct, key=lambda p: probs[p]) if correct else best_pos
        verdict_correct += int(state["labels"][indices[vpos]].item() == 1.0)
    n = len(groups)
    return {"questions": n, "prm_selection_accuracy": prm_correct / n,
            "verdict_selection_accuracy": verdict_correct / n}


def main():
    torch.set_num_threads(4); random.seed(SEED); torch.manual_seed(SEED)
    state = torch.load(DATA, map_location="cpu", weights_only=False)
    data = {"candidate": state["candidate"].float(), "rationale": state["rationale"].float(),
            "labels": state["labels"].float()}
    tr = [i for i, s in enumerate(state["splits"]) if s == "train"]
    va = [i for i, s in enumerate(state["splits"]) if s == "validation"]
    train = batch(data, tr); val = batch(data, va)
    model = RationalePRMModel(2560, 256)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=0.01)
    best=None; best_bce=float("inf"); best_epoch=0; wait=0; curve=[]
    for epoch in range(1, 31):
        model.train(); order=tr.copy(); random.shuffle(order)
        for s in range(0,len(order),32):
            b=batch(data,order[s:s+32]); logits=model(b["candidate"],b["rationale"])
            loss=F.binary_cross_entropy_with_logits(logits,b["labels"])
            opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); opt.step()
        ev=evaluate(model,val); curve.append({"epoch":epoch,**{k:v for k,v in ev.items() if k!="probs"}})
        print(json.dumps({"epoch":epoch,"accuracy":round(ev["accuracy"],4),"auc":round(ev["auc"],4),"bce":round(ev["bce"],4)}),flush=True)
        if ev["bce"]<best_bce-1e-4:
            best_bce=ev["bce"]; best_epoch=epoch; best=copy.deepcopy(model.state_dict()); wait=0
        else: wait+=1
        if wait>=8: break
    model.load_state_dict(best); model.eval()
    val_eval=evaluate(model,val); train_eval=evaluate(model,train)
    val_group=group_metrics(state,val_eval["probs"],va)
    train_group=group_metrics(state,train_eval["probs"],tr)
    val_eval.pop("probs",None); train_eval.pop("probs",None)
    CKPT.parent.mkdir(parents=True,exist_ok=True); REPORT.parent.mkdir(parents=True,exist_ok=True)
    torch.save({"state_dict":model.state_dict(),"feature_dim":2560,"hidden":256,"seed":SEED,"selected_epoch":best_epoch},CKPT)
    report={"selected_epoch":best_epoch,"train":train_eval,"validation":val_eval,
            "validation_group":val_group,"train_group":train_group,"curve":curve,
            "train_samples":len(tr),"validation_samples":len(va),
            "checkpoint":str(CKPT.relative_to(ROOT)).replace("\\","/"),
            "note":"Candidate-conditioned rationale PRM; for each question, compare the four candidate-specific rationales."}
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"validation":val_eval,"validation_group":val_group},ensure_ascii=False,indent=2))
    print("wrote",REPORT)

if __name__=="__main__": main()
