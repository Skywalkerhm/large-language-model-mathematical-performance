import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\src\readerplus\__init__.py")
t=p.read_text(encoding="utf-8")
t=t.replace('from .pipeline_prm import RationaleReaderPlusPipeline\\nfrom .pipeline_nrn import NativeReaderNativePipeline',
'''from .pipeline_prm import RationaleReaderPlusPipeline
from .pipeline_nrn import NativeReaderNativePipeline''')
p.write_text(t,encoding='utf-8')
print('fixed init nrn')
