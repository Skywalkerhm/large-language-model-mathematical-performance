import json, pathlib, re
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NATIVE_READER_NATIVE_PILOT_V2.json")
d=json.loads(p.read_text(encoding="utf-8"))
conflicts=0; parsed=0; native_correct=0; corrected=0
for r in d["records"]:
    m=re.search(r"Final answer:\s*([1-4])",r["solution"],re.I)
    idx=int(m.group(1))-1 if m else None
    r["solution_final_index"]=idx
    r["solution_final_correct"]=idx==r["gold_index"] if idx is not None else False
    r["reader_solution_conflict"]=idx is not None and idx!=r["selected"]["answer_index"]
    if idx is not None: parsed+=1
    if r["solution_final_correct"]: native_correct+=1
    if r["reader_solution_conflict"]:
        conflicts+=1
        if r["solution_final_correct"] and not r["selected_correct"]: corrected+=1
d["analysis"]={"parsed_final":parsed,"solution_final_correct":native_correct,
               "conflicts":conflicts,"native_corrected_reader":corrected,
               "count":len(d["records"])}
path=p.parent/"NATIVE_READER_NATIVE_PILOT_V2_ANALYSIS.json"
path.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(d["analysis"],ensure_ascii=False,indent=2))
print("wrote",path)
