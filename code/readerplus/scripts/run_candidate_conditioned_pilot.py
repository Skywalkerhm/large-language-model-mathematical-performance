from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator, RationalePRMVerifier, ReaderV3
from readerplus.config import QUESTIONS, OUTPUT_DIR


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=16)
    ap.add_argument("--max-new-tokens", type=int, default=96)
    ap.add_argument("--output", type=str, default="")
    args = ap.parse_args()
    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    if args.limit: rows = rows[:args.limit]
    reader = ReaderV3()
    gen = NativeGenerator()
    prm = RationalePRMVerifier(ROOT / "checkpoints/rationale_prm_v3_candidate_conditioned_4b.pt")
    records=[]; started=time.perf_counter()
    for qi,row in enumerate(rows,1):
        gold=int(row["gold_index"]); cands=row["candidates"]
        rd=reader.score(row["question"],cands)
        samples=gen.generate_candidate_rationales(row["question"],cands,samples_per_candidate=1,
                                                   max_new_tokens=args.max_new_tokens,temperature=0.7)
        scores=[0.0]*4; verdicts=[None]*4
        for s in samples:
            score=prm.score(row["question"],cands[s.candidate_index],s.rationale)
            scores[s.candidate_index]=score; verdicts[s.candidate_index]=s.verdict
        # normalize PRM scores
        total=sum(scores) or 1.0; prm_norm=[x/total for x in scores]
        prm_choice=max(range(4),key=lambda i:scores[i])
        correct=[i for i,v in enumerate(verdicts) if v=="CORRECT"]
        verdict_choice=max(correct,key=lambda i:scores[i]) if correct else prm_choice
        def combine(alpha):
            p=[alpha*rd.probabilities[i]+(1-alpha)*prm_norm[i] for i in range(4)]
            t=sum(p); p=[x/t for x in p]
            return max(range(4),key=lambda i:p[i]),p
        c9,p9=combine(0.9); c7,p7=combine(0.7)
        records.append({"id":row["id"],"subject":row.get("subject",""),"gold_index":gold,
                        "reader_answer":rd.answer_index,"reader_correct":rd.answer_index==gold,
                        "prm_scores":[round(x,6) for x in scores],"verdicts":verdicts,
                        "prm_choice":prm_choice,"prm_correct":prm_choice==gold,
                        "verdict_choice":verdict_choice,"verdict_correct":verdict_choice==gold,
                        "combined_alpha09":c9,"combined_alpha09_correct":c9==gold,
                        "combined_alpha07":c7,"combined_alpha07_correct":c7==gold})
        if qi%4==0 or qi==len(rows):
            print(json.dumps({"progress":qi,"total":len(rows),
                              "reader_acc":round(sum(int(r["reader_correct"]) for r in records)/len(records),4),
                              "prm_acc":round(sum(int(r["prm_correct"]) for r in records)/len(records),4),
                              "verdict_acc":round(sum(int(r["verdict_correct"]) for r in records)/len(records),4)}),flush=True)
    elapsed=time.perf_counter()-started
    summary={"count":len(records),
             "reader_accuracy":sum(int(r["reader_correct"]) for r in records)/len(records),
             "prm_accuracy":sum(int(r["prm_correct"]) for r in records)/len(records),
             "verdict_accuracy":sum(int(r["verdict_correct"]) for r in records)/len(records),
             "combined_alpha09_accuracy":sum(int(r["combined_alpha09_correct"]) for r in records)/len(records),
             "combined_alpha07_accuracy":sum(int(r["combined_alpha07_correct"]) for r in records)/len(records),
             "seconds":round(elapsed,3),"native_generated_tokens":gen.last_generated_tokens,
             "records":records,
             "note":"candidate-conditioned verification: four candidate-specific rationales per question; PRM v3 selects/reranks; no external tools."}
    out=Path(args.output) if args.output else OUTPUT_DIR/"CANDIDATE_CONDITIONED_PILOT.json"
    out.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:summary[k] for k in ("count","reader_accuracy","prm_accuracy","verdict_accuracy","combined_alpha09_accuracy","combined_alpha07_accuracy","seconds","native_generated_tokens")},ensure_ascii=False,indent=2))
    print("wrote",out)

if __name__=="__main__": main()
