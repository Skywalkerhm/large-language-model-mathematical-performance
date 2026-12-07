import json, pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NRN_TEST_358.json")
d=json.loads(p.read_text(encoding="utf-8"))
recs=d["records"]
slow=[r for r in recs if r["route"]=="slow"]
fast=[r for r in recs if r["route"]=="fast"]
print("slow",len(slow),"reader_no_correct",sum(int(r["reader_no"]["answer_index"]==r["gold_index"]) for r in slow),"with_correct",sum(int(r["reader_with"]["answer_index"]==r["gold_index"]) for r in slow),"final_correct",sum(int(r["correct"]) for r in slow))
print("fast",len(fast),"reader_correct",sum(int(r["reader_no"]["answer_index"]==r["gold_index"]) for r in fast))
parsed=[r for r in slow if r["native_final_index"] is not None]
print("parsed",len(parsed),"native_correct",sum(int(r["native_final_index"]==r["gold_index"]) for r in parsed),"conflicts",sum(int(r["conflict"]) for r in slow),"corrected_correct",sum(int(r["correct"]) for r in slow if r["corrected"]))
print("overall reader",sum(int(r["reader_no"]["answer_index"]==r["gold_index"]) for r in recs),"final",sum(int(r["correct"]) for r in recs))
from collections import defaultdict
for label,sub in [("all",recs),("slow",slow),("fast",fast)]:
    by=defaultdict(lambda:[0,0])
    for r in sub:
        by[r["subject"]][0]+=int(r["correct"]); by[r["subject"]][1]+=1
    print(label,{k:(v[0],v[1]) for k,v in sorted(by.items())})
