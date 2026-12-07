from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus import NativeGenerator
from readerplus.generator import parse_option
from readerplus.config import SEMSTATE

VAL = ROOT / "reports/NRN_VALIDATION_32.json"
TEST = ROOT / "reports/NRN_TEST_358.json"
VAL_SRC = SEMSTATE / "data/normalized/math_answer_reader_v1.jsonl"
TEST_SRC = SEMSTATE / "data/normalized/math500_five_head_numeric.jsonl"
OUT = ROOT / "reports/NRN_FALLBACK_EVAL.json"
CONFLICT = 0.70


def evaluate(records, choices, use_fallback, fallback_conf=None):
    correct=0; used=0; correct_used=0
    for r in records:
        if r.get("route","slow")=="fast":
            final=r["reader_no"]["answer_index"]
        else:
            final=r["reader_with"]["answer_index"]
            nf=r.get("native_final_index")
            if nf is not None and nf!=final and r["reader_with"]["confidence"]<CONFLICT:
                final=nf
            fb=choices.get(r["id"])
            if use_fallback and fb is not None:
                used+=1
                if fb!=final and (fallback_conf is None or r["reader_with"]["confidence"]<fallback_conf):
                    final=fb
        correct+=int(final==r["gold_index"])
        correct_used+=int(final==r["gold_index"] and choices.get(r["id"]) is not None and final==choices[r["id"]])
    return {"accuracy":correct/len(records),"correct":correct,"used":used,"correct_used":correct_used}


def main():
    val=json.loads(VAL.read_text(encoding="utf-8")); test=json.loads(TEST.read_text(encoding="utf-8"))
    val_src={r["id"]:r for r in (json.loads(l) for l in VAL_SRC.read_text(encoding="utf-8").splitlines() if l)}
    test_src={r["id"]:r for r in (json.loads(l) for l in TEST_SRC.read_text(encoding="utf-8").splitlines() if l)}
    gen=NativeGenerator()
    def fallback(records,src):
        out={}; raws={}
        for r in records:
            if r.get("route","slow")!="slow" or r["native_final_index"] is not None: continue
            row=src[r["id"]]
            text=gen.generate_choice_from_solution(row["question"],row["candidates"],r["solution"])
            out[r["id"]]=parse_option(text); raws[r["id"]]=text
            print(json.dumps({"id":r["id"],"fallback":out[r["id"]],"raw":text[:40]}),flush=True)
        return out,raws
    val_choices,val_raw=fallback(val["records"],val_src)
    test_choices,test_raw=fallback(test["records"],test_src)
    val_unparsed=[r for r in val["records"] if r.get("route","slow")=="slow" and r["native_final_index"] is None]
    test_unparsed=[r for r in test["records"] if r.get("route","slow")=="slow" and r["native_final_index"] is None]
    val_fb_correct=sum(int(val_choices.get(r["id"])==r["gold_index"]) for r in val_unparsed)
    test_fb_correct=sum(int(test_choices.get(r["id"])==r["gold_index"]) for r in test_unparsed)
    val_current=evaluate(val["records"],val_choices,False)
    val_always=evaluate(val["records"],val_choices,True)
    val_gated=evaluate(val["records"],val_choices,True,CONFLICT)
    test_current=evaluate(test["records"],test_choices,False)
    test_always=evaluate(test["records"],test_choices,True)
    test_gated=evaluate(test["records"],test_choices,True,CONFLICT)
    out={"validation":{"unparsed":len(val_unparsed),"fallback_parsed":len(val_choices),
                        "fallback_correct":val_fb_correct,"current":val_current,
                        "fallback_always":val_always,"fallback_gated":val_gated},
         "test":{"unparsed":len(test_unparsed),"fallback_parsed":len(test_choices),
                 "fallback_correct":test_fb_correct,"current":test_current,
                 "fallback_always":test_always,"fallback_gated":test_gated},
         "fallback_choices":{"validation":val_choices,"test":test_choices},
         "fallback_raw":{"validation":val_raw,"test":test_raw},
         "note":"Fallback: if a solution has no parseable Final answer, ask Native to choose an option from the partial solution. Gated policy only replaces Reader when Reader confidence < 0.70."}
    OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:out[k] for k in ("validation","test")},ensure_ascii=False,indent=2))
    print("wrote",OUT)

if __name__=="__main__": main()
