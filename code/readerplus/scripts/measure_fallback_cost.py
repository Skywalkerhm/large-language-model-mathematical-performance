from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator
from readerplus.config import SEMSTATE

VAL = ROOT / "reports/NRN_VALIDATION_32.json"
TEST = ROOT / "reports/NRN_TEST_358.json"
VAL_SRC = SEMSTATE / "data/normalized/math_answer_reader_v1.jsonl"
TEST_SRC = SEMSTATE / "data/normalized/math500_five_head_numeric.jsonl"
OUT = ROOT / "reports/NRN_FALLBACK_COST.json"


def main():
    val=json.loads(VAL.read_text(encoding="utf-8")); test=json.loads(TEST.read_text(encoding="utf-8"))
    vsrc={r["id"]:r for r in (json.loads(l) for l in VAL_SRC.read_text(encoding="utf-8").splitlines() if l)}
    tsrc={r["id"]:r for r in (json.loads(l) for l in TEST_SRC.read_text(encoding="utf-8").splitlines() if l)}
    gen=NativeGenerator()
    out={"validation":{},"test":{}}
    for label,records,src in (("validation",val["records"],vsrc),("test",test["records"],tsrc)):
        calls=0; tin=tout=0; sec=0.0
        for r in records:
            if r.get("route","slow")!="slow" or r.get("native_final_index") is not None: continue
            row=src[r["id"]]
            before_in=gen.last_input_tokens; before_out=gen.last_generated_tokens
            st=time.perf_counter()
            gen.generate_choice_from_solution(row["question"],row["candidates"],r["solution"])
            sec+=time.perf_counter()-st
            tin+=gen.last_input_tokens-before_in; tout+=gen.last_generated_tokens-before_out
            calls+=1
        out[label]={"calls":calls,"input_tokens":tin,"generated_tokens":tout,"seconds":round(sec,3)}
        print(json.dumps({label:out[label]}),flush=True)
    OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print("wrote",OUT)

if __name__=="__main__": main()
