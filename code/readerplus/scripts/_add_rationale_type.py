import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\types.py")
t=p.read_text(encoding="utf-8")
add='''

@dataclass
class RationaleSample:
    rationale: str
    answer_index: int | None
    raw: str
'''
if 'class RationaleSample' not in t:
    t=t.rstrip()+add+"\n"
p.write_text(t,encoding='utf-8')
print('added RationaleSample')
