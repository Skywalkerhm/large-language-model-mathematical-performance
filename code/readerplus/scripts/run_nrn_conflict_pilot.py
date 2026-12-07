from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import ConflictAwareNRNPipeline, NativeGenerator, ReaderV3
from readerplus.config import QUESTIONS, OUTPUT_DIR


def as_decision(d):
    return {"answer_index": d.answer_index, "confidence": round(d.confidence, 6),
            "margin": round(d.margin, 6), "probabilities": [round(x, 6) for x in d.probabilities]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=16)
    ap.add_argument("--confidence-threshold", type=float, default=0.40)
    ap.add_argument("--output", type=str, default="")
    args = ap.parse_args()
    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    if args.limit: rows = rows[:args.limit]
    reader = ReaderV3(); generator = NativeGenerator()
    pipe = ConflictAwareNRNPipeline(reader, generator, args.confidence_threshold)
    records=[]; started=time.perf_counter()
    for i,row in enumerate(rows,1):
        gold=int(row["gold_index"]); out=pipe.run(row["id"],row["question"],row["candidates"])
        rd=out["reader"]; nf=out["native_final_index"]
        records.append({
            "id":row["id"],"subject":row.get("subject",""),"gold_index":gold,
            "analysis":out["analysis"],"reader":as_decision(rd),"reader_correct":rd.answer_index==gold,
            "solution":out["solution"],"native_final_index":nf,
            "native_final_correct":nf==gold if nf is not None else False,
            "conflict":out["conflict"],"corrected":out["corrected"],
            "final_index":out["final_index"],"final_correct":out["final_index"]==gold,
            "native_generated_tokens":out["native_generated_tokens"],
        })
        if i%4==0 or i==len(rows):
            print(json.dumps({"progress":i,"total":len(rows),
                              "reader_acc":round(sum(int(r["reader_correct"]) for r in records)/len(records),4),
                              "final_acc":round(sum(int(r["final_correct"]) for r in records)/len(records),4)}),flush=True)
    elapsed=time.perf_counter()-started
    conflicts=[r for r in records if r["conflict"]]
    corrected=[r for r in records if r["corrected"]]
    summary={"count":len(records),
             "reader_correct":sum(int(r["reader_correct"]) for r in records),
             "reader_accuracy":sum(int(r["reader_correct"]) for r in records)/len(records),
             "native_final_parsed":sum(1 for r in records if r["native_final_index"] is not None),
             "native_final_correct":sum(int(r["native_final_correct"]) for r in records),
             "conflicts":len(conflicts),"corrected":len(corrected),
             "corrected_correct":sum(int(r["final_correct"]) for r in corrected),
             "final_correct":sum(int(r["final_correct"]) for r in records),
             "final_accuracy":sum(int(r["final_correct"]) for r in records)/len(records),
             "seconds":round(elapsed,3),
             "native_generated_tokens":sum(r["native_generated_tokens"] for r in records),
             "config":{"confidence_threshold":args.confidence_threshold},
             "records":records,
             "note":"Native analysis -> Reader judgment -> Native derivation -> confidence-gated conflict correction. No external tools."}
    out=Path(args.output) if args.output else OUTPUT_DIR/"NATIVE_READER_NATIVE_CONFLICT_PILOT.json"
    out.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:summary[k] for k in ("count","reader_correct","reader_accuracy","native_final_parsed","native_final_correct","conflicts","corrected","corrected_correct","final_correct","final_accuracy","seconds","native_generated_tokens")},ensure_ascii=False,indent=2))
    print("wrote",out)

if __name__=="__main__": main()
