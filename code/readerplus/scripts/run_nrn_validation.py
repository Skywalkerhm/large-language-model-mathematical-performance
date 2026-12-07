from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator, ReaderV3
from readerplus.config import SEMSTATE

SOURCE = SEMSTATE / "data/normalized/math_answer_reader_v1.jsonl"
FEATURES = SEMSTATE / "data/features/math_answer_reader_v1_4b.pt"
OUT = ROOT / "reports/NRN_VALIDATION_32.json"


def parse_final(text):
    m = re.search(r"Final answer:\s*([1-4])", text or "", re.I)
    return int(m.group(1)) - 1 if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=32)
    ap.add_argument("--solution-max-tokens", type=int, default=512)
    args = ap.parse_args()
    import torch
    selected = set(torch.load(FEATURES, map_location="cpu", weights_only=False)["selected_ids"])
    rows = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines() if line]
    pool = [r for r in rows if r["split"] == "validation" and r["id"] not in selected]
    pool.sort(key=lambda r: hashlib.sha256((r["id"] + ":nrn-validation").encode()).hexdigest())
    rows = pool[:args.limit]
    reader = ReaderV3(); gen = NativeGenerator()
    records=[]; started=time.perf_counter()
    for i,row in enumerate(rows,1):
        gold=int(row["gold_index"]); cands=row["candidates"]
        analysis=gen.generate_analysis(row["question"],cands)
        no=reader.score(row["question"],cands)
        witha=reader.score(row["question"],cands,analysis=analysis)
        solution=gen.generate_solution(row["question"],cands,witha.answer_index,analysis,max_new_tokens=args.solution_max_tokens)
        nf=parse_final(solution)
        records.append({"id":row["id"],"subject":row.get("subject",""),"gold_index":gold,
                        "analysis":analysis,
                        "reader_no":{"answer_index":no.answer_index,"confidence":no.confidence,"margin":no.margin,"probabilities":no.probabilities},
                        "reader_with":{"answer_index":witha.answer_index,"confidence":witha.confidence,"margin":witha.margin,"probabilities":witha.probabilities},
                        "solution":solution,"native_final_index":nf,
                        "solution_chars":len(solution),
                        "native_generated_tokens":gen.last_generated_tokens})
        if i%4==0 or i==len(rows):
            print(json.dumps({"progress":i,"total":len(rows),"seconds":round(time.perf_counter()-started,1)}),flush=True)
    # Offline grid over routing/conflict thresholds; generation was done for all validation questions.
    grid=[]
    for fast in (0.3,0.4,0.5,0.55,0.6,0.65,0.7):
        for conflict in (0.4,0.5,0.55,0.6,0.65,0.7):
            correct=0; slow=0; corrected=0
            for r in records:
                if r["reader_no"]["confidence"]>=fast:
                    final=r["reader_no"]["answer_index"]
                else:
                    slow+=1
                    final=r["reader_with"]["answer_index"]
                    if r["native_final_index"] is not None and r["native_final_index"]!=final and r["reader_with"]["confidence"]<conflict:
                        final=r["native_final_index"]; corrected+=1
                correct+=int(final==r["gold_index"])
            grid.append({"fast_threshold":fast,"conflict_threshold":conflict,
                         "accuracy":correct/len(records),"correct":correct,"slow_count":slow,"corrected":corrected})
    grid.sort(key=lambda x:(-x["accuracy"],x["slow_count"],-x["conflict_threshold"]))
    out={"count":len(records),"grid":grid,"best":grid[0],"records":records,
         "config":{"solution_max_tokens":args.solution_max_tokens},
         "note":"Validation-only N-R-N protocol calibration; 32 MATH train validation questions not used for Reader checkpoint selection. Thresholds chosen here, not on the 358 test."}
    OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"best":grid[0],"top5":grid[:5],"seconds":round(time.perf_counter()-started,1)},ensure_ascii=False,indent=2))
    print("wrote",OUT)

if __name__=="__main__": main()
