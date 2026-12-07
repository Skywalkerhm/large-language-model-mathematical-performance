import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\runtime.py")
t=p.read_text(encoding="utf-8")
if 'SEMSTATE_MATH_IDLE_SECONDS' not in t:
    t='import os\nos.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"\n\n'+t
p.write_text(t,encoding='utf-8')
print('patched idle unload')
