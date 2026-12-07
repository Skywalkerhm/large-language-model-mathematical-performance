import json, pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\reports\NRN_VALIDATION_32.json")
d=json.loads(p.read_text(encoding="utf-8"))
for x in d["grid"]:
    if x["fast_threshold"] in (0.4,0.5,0.55,0.6,0.65,0.7):
        print(x)
