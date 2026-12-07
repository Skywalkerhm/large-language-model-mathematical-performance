import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\scripts\run_parse_fallback_eval.py")
t=p.read_text(encoding="utf-8")
t=t.replace('val_unparsed=[r for r in val["records"] if r["route"]=="slow" and r["native_final_index"] is None]',
            'val_unparsed=[r for r in val["records"] if r.get("route","slow")=="slow" and r["native_final_index"] is None]',1)
t=t.replace('test_unparsed=[r for r in test["records"] if r["route"]=="slow" and r["native_final_index"] is None]',
            'test_unparsed=[r for r in test["records"] if r.get("route","slow")=="slow" and r["native_final_index"] is None]',1)
p.write_text(t,encoding='utf-8')
print('patched route key')
