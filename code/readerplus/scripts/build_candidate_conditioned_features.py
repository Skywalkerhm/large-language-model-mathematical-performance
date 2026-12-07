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

SOURCE = ROOT / "data/candidate_conditioned_rationales_v1.jsonl"
OUT = ROOT / "data/features/rationale_prm_v3_candidate_conditioned_4b.pt"


def main() -> None:
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines() if line]
    native = get_native()
    enc = RationaleEncoder(native.model, native.tokenizer, max_tokens=4096)
    cand=[]; rat=[]; labels=[]; splits=[]; ids=[]; subjects=[]; verdicts=[]; candidate_indices=[]
    started=time.perf_counter()
    for i,row in enumerate(rows,1):
        f=enc.encode(row["question"],row["candidate"],row["rationale"])
        cand.append(f.candidate); rat.append(f.rationale); labels.append(row["label"])
        splits.append(row["split"]); ids.append(row["id"]); subjects.append(row["subject"])
        verdicts.append(row.get("verdict")); candidate_indices.append(row["candidate_index"])
        if i%32==0 or i==len(rows): print(json.dumps({"progress":i,"total":len(rows),"seconds":round(time.perf_counter()-started,1)}),flush=True)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    torch.save({"candidate":torch.stack(cand),"rationale":torch.stack(rat),
                "labels":torch.tensor(labels,dtype=torch.float32),"splits":splits,"ids":ids,
                "subjects":subjects,"verdicts":verdicts,"candidate_indices":candidate_indices,
                "seconds":round(time.perf_counter()-started,1)},OUT)
    print(json.dumps({"wrote":str(OUT),"shape":list(torch.stack(cand).shape),"positive":int(sum(labels)),"total":len(labels)}),flush=True)

if __name__=="__main__": main()
