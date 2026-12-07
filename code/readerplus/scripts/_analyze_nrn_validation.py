import json, pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NRN_VALIDATION_32.json")
d=json.loads(p.read_text(encoding="utf-8"))
recs=d["records"]
no=sum(1 for r in recs if r["reader_no"]["answer_index"]==r["gold_index"])
witha=sum(1 for r in recs if r["reader_with"]["answer_index"]==r["gold_index"])
parsed=sum(1 for r in recs if r["native_final_index"] is not None)
native=sum(1 for r in recs if r["native_final_index"]==r["gold_index"])
conf=sum(1 for r in recs if r["native_final_index"] is not None and r["native_final_index"]!=r["reader_with"]["answer_index"])
print("count",len(recs),"reader_no",no,no/len(recs),"reader_with",witha,witha/len(recs),"native_parsed",parsed,"native_correct",native,"conflicts",conf)
print("best",d["best"])
