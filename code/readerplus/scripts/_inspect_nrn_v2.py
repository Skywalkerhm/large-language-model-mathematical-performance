import json, pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NATIVE_READER_NATIVE_PILOT_V2.json")
d=json.loads(p.read_text(encoding="utf-8"))
for r in d["records"][:3]:
    print("ID",r["id"],"gold",r["gold_index"],"no",r["reader_no_analysis"]["answer_index"],"with",r["reader_with_analysis"]["answer_index"],"final",r["solution_has_final"])
    print("ANALYSIS:",repr(r["analysis"][:300]))
    print("SOLUTION tail:",repr(r["solution"][-300:]))
    print("---")
