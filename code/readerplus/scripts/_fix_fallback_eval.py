import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\run_parse_fallback_eval.py")
t=p.read_text(encoding="utf-8")
old='''def evaluate(records, choices, use_fallback, fallback_conf=None):
    correct=0; used=0; correct_used=0
    for r in records:
        reader=r["reader_with"]["answer_index"]
        final=reader
        fb=choices.get(r["id"])
        if use_fallback and fb is not None:
            used+=1
            if fb!=reader and (fallback_conf is None or r["reader_with"]["confidence"]<fallback_conf):
                final=fb
        if r["route"]=="slow" and r["native_final_index"] is not None:
            # existing parsed records keep their original final
            final=r["final_index"]
        correct+=int(final==r["gold_index"])
        correct_used+=int(final==r["gold_index"] and fb is not None and final==fb)
    return {"accuracy":correct/len(records),"correct":correct,"used":used,"correct_used":correct_used}'''
new='''def evaluate(records, choices, use_fallback, fallback_conf=None):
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
    return {"accuracy":correct/len(records),"correct":correct,"used":used,"correct_used":correct_used}'''
if old not in t: raise SystemExit('evaluate anchor missing')
t=t.replace(old,new,1)
t=t.replace('if r["route"]!="slow" or r["native_final_index"] is not None: continue','if r.get("route","slow")!="slow" or r["native_final_index"] is not None: continue',1)
p.write_text(t,encoding='utf-8')
print('patched fallback eval')
