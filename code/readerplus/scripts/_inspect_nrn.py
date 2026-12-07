import json, pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NATIVE_READER_NATIVE_PILOT.json")
d=json.loads(p.read_text(encoding="utf-8"))
for r in d["records"][:2]:
    print("ID",r["id"],"gold",r["gold_index"],"no",r["reader_no_analysis"],"with",r["reader_with_analysis"])
    print("ANALYSIS:",repr(r["analysis"][:500]))
    print("SOLUTION tail:",repr(r["solution"][-500:]))
    print("chars",r["solution_chars"],"eq",r["solution_equation_count"])
    print("---")
