from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator, NativeReaderNativePipeline, ReaderV3
from readerplus.config import QUESTIONS, OUTPUT_DIR


def as_decision(d):
    return {"answer_index": d.answer_index, "confidence": round(d.confidence, 6),
            "margin": round(d.margin, 6), "probabilities": [round(x, 6) for x in d.probabilities]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--output", type=str, default="")
    args = ap.parse_args()
    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    if args.limit: rows = rows[:args.limit]
    reader = ReaderV3()
    generator = NativeGenerator()
    pipe = NativeReaderNativePipeline(reader, generator)
    records=[]; started=time.perf_counter()
    for i,row in enumerate(rows,1):
        gold=int(row["gold_index"]); cands=row["candidates"]
        out=pipe.run(row["id"],row["question"],cands,use_analysis_for_reader=True)
        no=out["reader_no_analysis"]; witha=out["reader_with_analysis"]; sel=out["selected"]
        solution=out["solution"]
        records.append({
            "id":row["id"],"subject":row.get("subject",""),"gold_index":gold,
            "analysis":out["analysis"],
            "reader_no_analysis":as_decision(no),"reader_no_analysis_correct":no.answer_index==gold,
            "reader_with_analysis":as_decision(witha),"reader_with_analysis_correct":witha.answer_index==gold,
            "selected":as_decision(sel),"selected_correct":sel.answer_index==gold,
            "solution":solution,
            "solution_chars":len(solution),
            "solution_has_steps":("step" in solution.lower()),
            "solution_has_final":("final answer" in solution.lower()),
            "solution_equation_count":solution.count("="),
            "native_input_tokens":out["native_input_tokens"],
            "native_generated_tokens":out["native_generated_tokens"],
        })
        if i%2==0 or i==len(rows):
            print(json.dumps({"progress":i,"total":len(rows),
                              "reader_no_acc":round(sum(int(r["reader_no_analysis_correct"]) for r in records)/len(records),4),
                              "reader_with_acc":round(sum(int(r["reader_with_analysis_correct"]) for r in records)/len(records),4)}),flush=True)
    elapsed=time.perf_counter()-started
    summary={"count":len(records),
             "reader_no_analysis_accuracy":sum(int(r["reader_no_analysis_correct"]) for r in records)/len(records),
             "reader_with_analysis_accuracy":sum(int(r["reader_with_analysis_correct"]) for r in records)/len(records),
             "selected_accuracy":sum(int(r["selected_correct"]) for r in records)/len(records),
             "analysis_helped":sum(1 for r in records if r["reader_with_analysis_correct"] and not r["reader_no_analysis_correct"]),
             "analysis_hurt":sum(1 for r in records if r["reader_no_analysis_correct"] and not r["reader_with_analysis_correct"]),
             "solution_has_steps":sum(int(r["solution_has_steps"]) for r in records),
             "solution_has_final":sum(int(r["solution_has_final"]) for r in records),
             "seconds":round(elapsed,3),
             "native_generated_tokens":sum(r["native_generated_tokens"] for r in records),
             "records":records,
             "note":"Native generates decision basis -> Reader selects -> Native writes derivation. No external tools; gold only for evaluation."}
    out=Path(args.output) if args.output else OUTPUT_DIR/"NATIVE_READER_NATIVE_PILOT.json"
    out.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:summary[k] for k in ("count","reader_no_analysis_accuracy","reader_with_analysis_accuracy","selected_accuracy","analysis_helped","analysis_hurt","solution_has_steps","solution_has_final","seconds","native_generated_tokens")},ensure_ascii=False,indent=2))
    print("wrote",out)

if __name__=="__main__": main()
