import json, pathlib, re
from collections import Counter
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NRN_TEST_358.json")
d=json.loads(p.read_text(encoding="utf-8"))
slow=[r for r in d["records"] if r["route"]=="slow"]
unparsed=[r for r in slow if r["native_final_index"] is None]
print("slow",len(slow),"unparsed",len(unparsed))
patterns={
 "boxed_digit": r"\\boxed\{\s*([1-4])\s*\}",
 "option_digit": r"[Oo]ption\s*([1-4])",
 "answer_is_digit": r"[Aa]nswer\s*(?:is|:)\s*([1-4])",
 "final_digit": r"[Ff]inal[^\n]{0,20}?([1-4])",
 "last_standalone": r"\b([1-4])\b(?![\s\S]*\b[1-4]\b)",
}
counts=Counter(); recovered=[]; correct=0
for r in unparsed:
    s=r["solution"] or ""
    found=None
    for name,pat in patterns.items():
        m=re.search(pat,s)
        if m: found=int(m.group(1))-1; counts[name]+=1; break
    if found is not None:
        ok=found==r["gold_index"]; correct+=int(ok)
        recovered.append((r["id"],r["gold_index"],found,ok,s[-160:]))
print("patterns",counts,"recovered",len(recovered),"correct",correct)
for x in recovered[:15]: print(x[0],"gold",x[1],"pred",x[2],"ok",x[3],"tail",repr(x[4]))
print("SAMPLE UNPARSED TAILS")
for r in unparsed[:8]: print(r["id"],repr((r["solution"] or "")[-300:]))
