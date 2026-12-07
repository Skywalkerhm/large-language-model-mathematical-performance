import json, pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NATIVE_READER_NATIVE_CONFLICT_PILOT.json")
d=json.loads(p.read_text(encoding="utf-8"))
for r in d["records"]:
    if r["conflict"]:
        print(r["id"],"gold",r["gold_index"],"reader",r["reader"]["answer_index"],"conf",r["reader"]["confidence"],"native",r["native_final_index"],"native_correct",r["native_final_correct"],"final",r["final_index"],"final_correct",r["final_correct"])
print("reader wrong but native final correct",sum(1 for r in d["records"] if not r["reader_correct"] and r["native_final_correct"]))
print("reader wrong",[(r["id"],r["reader"]["answer_index"],r["native_final_index"],r["reader"]["confidence"]) for r in d["records"] if not r["reader_correct"]])
