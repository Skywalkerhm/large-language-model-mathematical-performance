import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\generate_training_rationales.py")
t=p.read_text(encoding="utf-8")
t=t.replace('TRAIN_LIMIT = 400\nSAMPLES = 4','TRAIN_LIMIT = 200\nVAL_LIMIT = 32\nSAMPLES = 3',1)
t=t.replace('    val = [r for r in rows if r["split"] == "validation"]\n    train.sort(key=lambda r: hashlib.sha256((r["id"] + ":gen-prm").encode()).hexdigest())\n    selected = train[:TRAIN_LIMIT] + val',
'''    val = [r for r in rows if r["split"] == "validation"]
    train.sort(key=lambda r: hashlib.sha256((r["id"] + ":gen-prm").encode()).hexdigest())
    val.sort(key=lambda r: hashlib.sha256((r["id"] + ":gen-prm-val").encode()).hexdigest())
    selected = train[:TRAIN_LIMIT] + val[:VAL_LIMIT]''',1)
t=t.replace('max_new_tokens=128, temperature=0.8','max_new_tokens=96, temperature=0.7',1)
p.write_text(t,encoding='utf-8')
print('patched generation scale')
