
from __future__ import annotations
import hashlib,json,os,shutil,subprocess
from datetime import datetime
from pathlib import Path

WORKSPACE=Path(r'C:\Users\Admin\OneDrive\app\4bapi')
RP=WORKSPACE/'math/readerplus'; SEM=WORKSPACE/'math/semstate_math_lab'; OUTROOT=RP/'releases'
LIGHT=OUTROOT/'readerplus_nrn_portable_20261021_light'; FULL=OUTROOT/'readerplus_nrn_portable_20261021_full'
MODEL_SRC=WORKSPACE/'multi_question_decision_v1_20261014/runtime/models/4b'
LIGHT_ZIP=OUTROOT/'readerplus_nrn_portable_20261021_light.zip'; FULL_ZIP=OUTROOT/'readerplus_nrn_portable_20261021_full.zip'; FULL_TAR=OUTROOT/'readerplus_nrn_portable_20261021_full.tar'

def copy_file(src:Path,dst:Path):
 if not src.is_file(): raise FileNotFoundError(src)
 dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
def copy_tree(src:Path,dst:Path,ignore=None):
 if not src.exists(): raise FileNotFoundError(src)
 shutil.copytree(src,dst,dirs_exist_ok=True,ignore=ignore or shutil.ignore_patterns('__pycache__','*.pyc','.pytest_cache'))

def write(path:Path,text:str):
 path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text,encoding='utf-8')

def populate(root:Path):
 # Keep the original relative layout expected by readerplus/config.py.
 copy_tree(RP/'src/readerplus',root/'math/readerplus/src/readerplus')
 copy_tree(RP/'tests',root/'math/readerplus/tests')
 copy_tree(RP/'configs',root/'math/readerplus/configs')
 copy_tree(SEM/'src',root/'math/semstate_math_lab/src')
 (root/'math/semstate_math_lab/demo').mkdir(parents=True,exist_ok=True)
 copy_file(SEM/'demo/native_qwen.py',root/'math/semstate_math_lab/demo/native_qwen.py')
 copy_file(SEM/'demo/model_profile.py',root/'math/semstate_math_lab/demo/model_profile.py')
 write(root/'math/semstate_math_lab/demo/__init__.py','')
 # Production and audit scripts only.
 scripts=['run_readerplus_1000.py','run_native_1000.py','measure_readerplus_1000_cost.py','run_nrn_test_358.py','build_three_model_1000_summary.py','audit_math_test_strict_1000.py','audit_model_accuracy.py']
 for name in scripts: copy_file(RP/'scripts'/name,root/'math/readerplus/scripts'/name)
 # Reader checkpoint and frozen provenance.
 copy_file(SEM/'checkpoints/set_math_reader_v3_4b.pt',root/'math/semstate_math_lab/checkpoints/set_math_reader_v3_4b.pt')
 copy_file(SEM/'checkpoints/frozen/reader_best_v3_20261019_191616/FROZEN_READER_BEST.json',root/'math/semstate_math_lab/checkpoints/frozen/reader_best_v3_20261019_191616/FROZEN_READER_BEST.json')
 # Question sets and leakage-check inputs.
 for name in ['math500_five_head_numeric.jsonl','math_test_strict_1000_numeric.jsonl','math_answer_reader_v1.jsonl','hendrycks_math_train.jsonl']:
  copy_file(SEM/'data/normalized'/name,root/'math/semstate_math_lab/data/normalized'/name)
 for name in ['math500_five_head_numeric.json','math_test_strict_1000_numeric.json','math_answer_reader_v1.json','math500.json','hendrycks_math_prepared.json']:
  copy_file(SEM/'data/manifests'/name,root/'math/semstate_math_lab/data/manifests'/name)
 copy_file(SEM/'data/features/math_answer_reader_v1_4b.pt',root/'math/semstate_math_lab/data/features/math_answer_reader_v1_4b.pt')
 # Evaluation/evidence files needed by tests and for review.
 for name in ['READERPLUS_TEST_358_FINAL.json','NRN_VALIDATION_32.json','READERPLUS_LEAKAGE_AUDIT.json','THREE_MODEL_TEST_358_SUMMARY.json','THREE_MODEL_TEST_1000_SUMMARY.json','READERPLUS_TEST_1000.json','NATIVE_4B_TEST_1000.json','READERPLUS_TEST_1000_COST.json','MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.json','ACCURACY_RECHECK.json','TASK_FORMAT_AUDIT.json','MATH_SPLIT_PROVENANCE.json']:
  copy_file(RP/'reports'/name,root/'math/readerplus/reports'/name)
 for name in ['READERPLUS_VS_NATIVE_VS_DEEPSEEK41_ACCURACY.html','READERPLUS_VS_NATIVE_VS_DEEPSEEK41_1000.html','READERPLUS_LEAKAGE_AUDIT.html','MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.html','ACCURACY_RECHECK.html']:
  src=RP/'reports'/name
  if src.exists(): copy_file(src,root/'math/readerplus/reports'/name)
 write(root/'requirements.txt','''# ReaderPlus N-R-N portable runtime.\n# Install torch separately with the CUDA wheel appropriate for the target machine.\ntransformers==5.5.0\naccelerate==1.13.0\nsafetensors==0.8.0\nsympy==1.13.3\nnumpy>=1.26,<3\nhuggingface-hub>=0.30\npytest>=8.0\n''')
 write(root/'install.ps1','''$ErrorActionPreference = "Stop"\nSet-Location $PSScriptRoot\npython -m pip install --upgrade pip\n# For an NVIDIA CUDA 12.8 machine:\npython -m pip install torch==2.7.0 --index-url https://download.pytorch.org/whl/cu128\npython -m pip install -r requirements.txt\nWrite-Host "Install complete. Next: .\\verify.ps1"\n''')
 write(root/'verify.ps1','''$ErrorActionPreference = "Stop"\n$root = $PSScriptRoot\n$env:PYTHONPATH = Join-Path $root "math/readerplus/src"\n$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"\n$env:SEMSTATE_MATH_MODEL_DIR = Join-Path $root "math/semstate_math_lab/models/4b"\npython -m pytest (Join-Path $root "math/readerplus/tests") -q\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\nWrite-Host "Portable checks passed. Model directory: $env:SEMSTATE_MATH_MODEL_DIR"\n''')
 write(root/'run_smoke.ps1','''$ErrorActionPreference = "Stop"\n$root = $PSScriptRoot\n$model = Join-Path $root "math/semstate_math_lab/models/4b"\nif (-not (Test-Path (Join-Path $model "model.safetensors.index.json"))) { throw "Model not found. Use the full bundle or set SEMSTATE_MATH_MODEL_DIR." }\n$env:SEMSTATE_MATH_MODEL_DIR = $model\n$env:PYTHONPATH = Join-Path $root "math/readerplus/src"\n$env:PYTHONDONTWRITEBYTECODE = "1"\nSet-Location $root\npython "math/readerplus/scripts/run_readerplus_1000.py" --limit 5 --output-jsonl "math/readerplus/reports/READERPLUS_SMOKE.jsonl" --output-json "math/readerplus/reports/READERPLUS_SMOKE.json"\n''')
 write(root/'run_1000.ps1','''$ErrorActionPreference = "Stop"\n$root = $PSScriptRoot\n$model = Join-Path $root "math/semstate_math_lab/models/4b"\nif (-not (Test-Path (Join-Path $model "model.safetensors.index.json"))) { throw "Model not found. Use the full bundle or set SEMSTATE_MATH_MODEL_DIR." }\n$env:SEMSTATE_MATH_MODEL_DIR = $model\n$env:PYTHONPATH = Join-Path $root "math/readerplus/src"\n$env:PYTHONDONTWRITEBYTECODE = "1"\nSet-Location $root\npython "math/readerplus/scripts/run_readerplus_1000.py"\n''')
 write(root/'MODEL_SETUP.md','''# 4B 模型准备\n\n完整包已包含 `math/semstate_math_lab/models/4b/`。轻量包不包含权重，需要在目标机器准备：\n\n```powershell\npython -m pip install huggingface_hub\npython -m huggingface_hub.commands.huggingface_cli download Qwen/Qwen3.5-4B --revision 851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a --local-dir math/semstate_math_lab/models/4b\n```\n\n也可以用 `SEMSTATE_MATH_MODEL_DIR` 指向已有的 4B 模型目录。模型要求：Qwen3.5-4B，hidden_size=2560，32 layers，BF16；仅本机推理，不需要 API key。\n''')
 write(root/'README.md','''# ReaderPlus N-R-N 可迁移测试包\n\n这是当前 ReaderPlus 的 **Native → Reader → Native + partial-solution fallback** 版本，使用本地 Qwen3.5-4B，不调用外部 API、不使用 SymPy。\n\n## 目录\n\n```text\nmath/readerplus/                 ReaderPlus 代码、测试、配置和结果\nmath/semstate_math_lab/         Reader/Native runtime、Reader checkpoint、数据\n```\n\n## 环境\n\n- Python 3.11 或 3.12\n- NVIDIA GPU，建议至少 12 GB 显存；实际模型 BF16 约 9.3 GB\n- Windows PowerShell（也提供可手动执行的 Python 命令）\n- 完整包已包含模型；轻量包见 `MODEL_SETUP.md`\n\n## 安装和验证\n\n```powershell\n.\\install.ps1\n.\\verify.ps1\n```\n\n## 运行\n\n5 题 smoke test：\n\n```powershell\n.\\run_smoke.ps1\n```\n\n1,000 题全量：\n\n```powershell\n.\\run_1000.ps1\n```\n\n输出默认写入 `math/readerplus/reports/`。全量脚本支持断点续跑，重新执行会跳过已经完成的题目。\n\n## 数据口径\n\n- Reader 训练/验证来自 **MATH train split**。\n- 评测使用 **MATH official test split**；MATH-500 只是 test split 的 500 题子集。\n- 1,000 题 = 329 道旧 358 的严格干净题 + 671 道 MATH test 新题。\n- 与训练集 ID/原题重合为 0；训练模板 Jaccard 最高 0.7931，低于 0.80。\n- 题目是需要数学计算/推理的四选一最终答案题，不是分步证明评分。\n\n## 冻结参考结果\n\n旧 358 题：ReaderPlus 73.46%，4B Native 33.24%，DeepSeek-Flash 4.1 四顺序 73.46%。\n\n严格 1,000 题：ReaderPlus 69.30%，4B Native 38.90%，DeepSeek-Flash 4.1 四顺序 73.60%。\n\n重新运行会因 Native 生成采样和 fallback 分支产生小幅逐题变化；报告中的聚合值应重新计算。\n''')
 write(root/'LICENSE_NOTES.md','''# License / redistribution notes\n\n- Qwen3.5-4B model files are copied from the pinned upstream revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`; the model license is included in `math/semstate_math_lab/models/4b/LICENSE` and is Apache-2.0 for this copy.\n- MATH data is attributed to the original MATH/MATH-500 sources; keep the source manifests and do not strip attribution.\n- No API key is included in this bundle.\n''')
 write(root/'NO_API_KEYS.txt','This bundle intentionally contains no API keys and does not call external APIs.\n')

def digest(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
 return h.hexdigest()

def manifest(root:Path,include_model:bool):
 model_prov=json.loads((MODEL_SRC/'provenance.json').read_text(encoding='utf-8'))
 files=[]
 for p in sorted(root.rglob('*')):
  if not p.is_file(): continue
  if p.name == 'MANIFEST.json' or '__pycache__' in p.parts or '.pytest_cache' in p.parts: continue
  rel=str(p.relative_to(root)).replace('\\','/')
  rec={'path':rel,'bytes':p.stat().st_size}
  if include_model and '/models/4b/' in '/'+rel and p.name in model_prov.get('files',{}):
   rec['sha256']=model_prov['files'][p.name].get('sha256')
   rec['hash_source']='model provenance'
  else:
   rec['sha256']=digest(p)
  files.append(rec)
 write(root/'MANIFEST.json',json.dumps({'bundle':'ReaderPlus N-R-N portable','created':datetime.now().isoformat(),'includes_model_weights':include_model,'files':files},ensure_ascii=False,indent=2))

def main():
 OUTROOT.mkdir(parents=True,exist_ok=True)
 for target,include in [(LIGHT,False),(FULL,True)]:
  if target.exists(): raise SystemExit(f'refusing to overwrite existing bundle: {target}')
  populate(target)
  if include:
   copy_tree(MODEL_SRC,target/'math/semstate_math_lab/models/4b')
   copy_file(MODEL_SRC/'provenance.json',target/'math/semstate_math_lab/models/4b/provenance.json')
  manifest(target,include)
  print('built',target,flush=True)
 # Light zip and full tar/zip are created from the release parent.
 for folder,archive in [(LIGHT,LIGHT_ZIP),(FULL,FULL_ZIP)]:
  if archive.exists(): archive.unlink()
  subprocess.run(['tar.exe','-a','-c','-f',str(archive),folder.name],cwd=str(OUTROOT),check=True)
  print('archived',archive,archive.stat().st_size,flush=True)
 # A plain tar is a fallback for environments that cannot handle a >4GB zip.
 if FULL_TAR.exists(): FULL_TAR.unlink()
 subprocess.run(['tar.exe','-cf',str(FULL_TAR),FULL.name],cwd=str(OUTROOT),check=True)
 print('archived',FULL_TAR,FULL_TAR.stat().st_size,flush=True)

if __name__=='__main__': main()
