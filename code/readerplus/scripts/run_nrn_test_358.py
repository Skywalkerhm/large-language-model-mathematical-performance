from __future__ import annotations

import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator, ReaderV3
from readerplus.config import QUESTIONS, OUTPUT_DIR

FAST = 0.40
CONFLICT = 0.70
ANALYSIS_TOKENS = 96
SOLUTION_TOKENS = 512
OUT_JSONL = OUTPUT_DIR / "NRN_TEST_358.jsonl"
OUT_JSON = OUTPUT_DIR / "NRN_TEST_358.json"


def parse_final(text):
    m = re.search(r"Final answer:\s*([1-4])", text or "", re.I)
    return int(m.group(1)) - 1 if m else None


def main():
    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    done = set()
    if OUT_JSONL.exists():
        for line in OUT_JSONL.read_text(encoding="utf-8").splitlines():
            if line:
                try: done.add(json.loads(line)["id"])
                except Exception: pass
    reader = ReaderV3(); gen = NativeGenerator()
    started = time.perf_counter()
    out = OUT_JSONL.open("a", encoding="utf-8")
    for i,row in enumerate(rows,1):
        if row["id"] in done:
            continue
        cands = row["candidates"]; gold = int(row["gold_index"])
        no = reader.score(row["question"], cands)
        gen.last_generated_tokens = 0
        if no.confidence >= FAST:
            record = {"id":row["id"],"subject":row.get("subject",""),"gold_index":gold,
                      "route":"fast","reader_no":{"answer_index":no.answer_index,"confidence":no.confidence,"margin":no.margin,"probabilities":no.probabilities},
                      "reader_with":None,"analysis":None,"solution":None,"native_final_index":None,
                      "conflict":False,"corrected":False,"final_index":no.answer_index,
                      "correct":no.answer_index==gold,"native_generated_tokens":0}
        else:
            analysis = gen.generate_analysis(row["question"], cands, max_new_tokens=ANALYSIS_TOKENS)
            witha = reader.score(row["question"], cands, analysis=analysis)
            solution = gen.generate_solution(row["question"], cands, witha.answer_index, analysis,
                                              max_new_tokens=SOLUTION_TOKENS)
            nf = parse_final(solution)
            conflict = nf is not None and nf != witha.answer_index
            final = witha.answer_index; corrected=False
            if conflict and witha.confidence < CONFLICT:
                final = nf; corrected=True
            record = {"id":row["id"],"subject":row.get("subject",""),"gold_index":gold,
                      "route":"slow","reader_no":{"answer_index":no.answer_index,"confidence":no.confidence,"margin":no.margin,"probabilities":no.probabilities},
                      "reader_with":{"answer_index":witha.answer_index,"confidence":witha.confidence,"margin":witha.margin,"probabilities":witha.probabilities},
                      "analysis":analysis,"solution":solution,"native_final_index":nf,
                      "conflict":conflict,"corrected":corrected,"final_index":final,
                      "correct":final==gold,"native_generated_tokens":gen.last_generated_tokens}
        out.write(json.dumps(record,ensure_ascii=False)+"\n"); out.flush()
        if i%8==0 or i==len(rows):
            print(json.dumps({"progress":i,"total":len(rows),"seconds":round(time.perf_counter()-started,1)}),flush=True)
    out.close()
    records=[json.loads(line) for line in OUT_JSONL.read_text(encoding="utf-8").splitlines() if line]
    by_route=defaultdict(list)
    for r in records: by_route[r["route"]].append(r)
    summary={"count":len(records),
             "fast_count":len(by_route.get("fast",[])),"slow_count":len(by_route.get("slow",[])),
             "reader_no_accuracy":sum(int(r["reader_no"]["answer_index"]==r["gold_index"]) for r in records)/len(records),
             "final_correct":sum(int(r["correct"]) for r in records),
             "final_accuracy":sum(int(r["correct"]) for r in records)/len(records),
             "fast_accuracy":sum(int(r["correct"]) for r in by_route.get("fast",[]))/max(1,len(by_route.get("fast",[]))),
             "slow_accuracy":sum(int(r["correct"]) for r in by_route.get("slow",[]))/max(1,len(by_route.get("slow",[]))),
             "native_final_parsed":sum(1 for r in records if r["native_final_index"] is not None),
             "conflicts":sum(1 for r in records if r["conflict"]),
             "corrected":sum(1 for r in records if r["corrected"]),
             "corrected_correct":sum(int(r["correct"]) for r in records if r["corrected"]),
             "native_generated_tokens":sum(r["native_generated_tokens"] for r in records),
             "seconds":round(time.perf_counter()-started,1),
             "config":{"fast_threshold":FAST,"conflict_threshold":CONFLICT,
                       "analysis_max_tokens":ANALYSIS_TOKENS,"solution_max_tokens":SOLUTION_TOKENS},
             "records":records,
             "note":"Fixed validation protocol tested on independent 358 MATH-500 questions; thresholds fixed from 32-question validation."}
    OUT_JSON.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:summary[k] for k in ("count","fast_count","slow_count","reader_no_accuracy","final_correct","final_accuracy","fast_accuracy","slow_accuracy","native_final_parsed","conflicts","corrected","corrected_correct","native_generated_tokens","seconds")},ensure_ascii=False,indent=2))
    print("wrote",OUT_JSON)

if __name__=="__main__": main()
