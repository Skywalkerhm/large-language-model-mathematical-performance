import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\train_rationale_prm.py")
t=p.read_text(encoding="utf-8")
old='''def batch(data, idx):
    return {k: v[idx] for k, v in data.items()}'''
new='''def batch(data, idx):
    return {k: (v[idx] if torch.is_tensor(v) else [v[i] for i in idx]) for k, v in data.items()}'''
if old not in t: raise SystemExit('batch anchor missing')
t=t.replace(old,new,1)
p.write_text(t,encoding='utf-8')
print('patched batch')
