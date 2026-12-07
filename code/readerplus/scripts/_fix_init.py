import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\__init__.py")
t=p.read_text(encoding="utf-8")
t=t.replace('from .pipeline import ReaderPlusPipeline\\nfrom .pipeline_prm import RationaleReaderPlusPipeline\\nfrom .verifier import RationalePRMVerifier',
'''from .pipeline import ReaderPlusPipeline
from .pipeline_prm import RationaleReaderPlusPipeline
from .verifier import RationalePRMVerifier''')
p.write_text(t,encoding="utf-8")
print('fixed init')
