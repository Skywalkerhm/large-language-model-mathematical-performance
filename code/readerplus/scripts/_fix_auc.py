import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\train_rationale_prm.py")
t=p.read_text(encoding="utf-8")
old='''    pairs = sorted(zip(scores, labels), key=lambda x: x[0])'''
new='''    pairs = sorted(zip(scores, labels), key=lambda x: x[0], reverse=True)'''
if old not in t: raise SystemExit('auc sort anchor missing')
t=t.replace(old,new,1)
# In descending order, count positives seen before negatives.
old2='''        if y == 1: seen_pos += 1
        else: rank += seen_pos'''
new2='''        if y == 1: seen_pos += 1
        else: rank += seen_pos'''
# same body works with descending ordering
p.write_text(t,encoding='utf-8')
print('patched auc ordering')
