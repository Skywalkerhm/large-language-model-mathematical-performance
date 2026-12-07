import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\build_generated_prm_features.py")
t=p.read_text(encoding="utf-8")
t=t.replace('''        labels.append(row["label"]); splits.append(row["split"])''',
'''        labels.append(row["label"])
        # All generated rows are from the train source; create an ID-level holdout.
        h = int(__import__("hashlib").sha256((row["id"] + ":gen-prm-split").encode()).hexdigest()[:8], 16)
        splits.append("validation" if h % 5 == 0 else "train")''',1)
p.write_text(t,encoding='utf-8')
print('patched generated split')
