
from __future__ import annotations
import shutil
from pathlib import Path
WORKSPACE=Path(r'C:\Users\Admin\OneDrive\app\4bapi'); RP=WORKSPACE/'math/readerplus'; SEM=WORKSPACE/'math/semstate_math_lab'; OUTROOT=RP/'releases'
LIGHT=OUTROOT/'readerplus_nrn_independent_1024_20261021_light'; FULL=OUTROOT/'readerplus_nrn_independent_1024_20261021_full'; MODEL_SRC=WORKSPACE/'multi_question_decision_v1_20261014/runtime/models/4b'
def cf(src,dst):
 if not src.is_file(): raise FileNotFoundError(src)
 dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
def ct(src,dst):
 if not src.exists(): raise FileNotFoundError(src)
 shutil.copytree(src,dst,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.pytest_cache'))
def wr(p,t): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(t,encoding='utf-8')
def populate(root,full):
 ct(RP/'src/readerplus',root/'math/readerplus/src/readerplus'); ct(RP/'tests',root/'math/readerplus/tests'); ct(RP/'configs',root/'math/readerplus/configs'); ct(SEM/'src',root/'math/semstate_math_lab/src')
 (root/'math/semstate_math_lab/demo').mkdir(parents=True,exist_ok=True); cf(SEM/'demo/native_qwen.py',root/'math/semstate_math_lab/demo/native_qwen.py'); cf(SEM/'demo/model_profile.py',root/'math/semstate_math_lab/demo/model_profile.py'); wr(root/'math/semstate_math_lab/demo/__init__.py','')
 scripts=['run_readerplus_1000.py','run_readerplus_independent_1024_1000.py','run_native_1000.py','measure_readerplus_1000_cost.py','run_nrn_test_358.py','build_three_model_1000_summary.py','build_independent_1024_summary.py','render_independent_1024_report.py','audit_math_test_strict_1000.py','audit_independent_1024_1000.py','run_independent_prompt_100.py','select_independent_prompt_100.py']
 for n in scripts: cf(RP/'scripts'/n,root/'math/readerplus/scripts'/n)
 cf(SEM/'checkpoints/set_math_reader_v3_4b.pt',root/'math/semstate_math_lab/checkpoints/set_math_reader_v3_4b.pt'); cf(SEM/'checkpoints/frozen/reader_best_v3_20261019_191616/FROZEN_READER_BEST.json',root/'math/semstate_math_lab/checkpoints/frozen/reader_best_v3_20261019_191616/FROZEN_READER_BEST.json')
 for n in ['math500_five_head_numeric.jsonl','math_test_strict_1000_numeric.jsonl','math_answer_reader_v1.jsonl','hendrycks_math_train.jsonl']: cf(SEM/'data/normalized'/n,root/'math/semstate_math_lab/data/normalized'/n)
 for n in ['math500_five_head_numeric.json','math_test_strict_1000_numeric.json','math_answer_reader_v1.json','math500.json','hendrycks_math_prepared.json']: cf(SEM/'data/manifests'/n,root/'math/semstate_math_lab/data/manifests'/n)
 cf(SEM/'data/features/math_answer_reader_v1_4b.pt',root/'math/semstate_math_lab/data/features/math_answer_reader_v1_4b.pt')
 reports=['READERPLUS_TEST_358_FINAL.json','NRN_VALIDATION_32.json','READERPLUS_LEAKAGE_AUDIT.json','THREE_MODEL_TEST_358_SUMMARY.json','THREE_MODEL_TEST_1000_SUMMARY.json','READERPLUS_TEST_1000.json','NATIVE_4B_TEST_1000.json','READERPLUS_TEST_1000_COST.json','MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.json','ACCURACY_RECHECK.json','TASK_FORMAT_AUDIT.json','MATH_SPLIT_PROVENANCE.json','READERPLUS_INDEPENDENT_1024_TEST_1000.json','READERPLUS_INDEPENDENT_1024_SUMMARY.json','INDEPENDENT_1024_RECHECK.json','INDEPENDENT_PROMPT_100_1024.json']
 for n in reports: cf(RP/'reports'/n,root/'math/readerplus/reports'/n)
 for n in ['READERPLUS_VS_NATIVE_VS_DEEPSEEK41_ACCURACY.html','READERPLUS_VS_NATIVE_VS_DEEPSEEK41_1000.html','READERPLUS_INDEPENDENT_1024_1000.html','READERPLUS_LEAKAGE_AUDIT.html','MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.html','ACCURACY_RECHECK.html','INDEPENDENT_PROMPT_100_REPORT.html','READERPLUS_PROMPT_REFERENCE_REVIEW.md']:
  s=RP/'reports'/n
  if s.exists(): cf(s,root/'math/readerplus/reports'/n)
 wr(root/'requirements.txt','''# ReaderPlus Independent-1024 portable runtime\ntransformers==5.5.0\naccelerate==1.13.0\nsafetensors==0.8.0\nsympy==1.13.3\nnumpy>=1.26,<3\nhuggingface-hub>=0.30\npytest>=8.0\n''')
 wr(root/'install.ps1','''$ErrorActionPreference = "Stop"\nSet-Location $PSScriptRoot\npython -m pip install --upgrade pip\npython -m pip install torch==2.7.0 --index-url https://download.pytorch.org/whl/cu128\npython -m pip install -r requirements.txt\nWrite-Host "Install complete. Next: .\\verify.ps1"\n''')
 wr(root/'verify.ps1','''$ErrorActionPreference = "Stop"\n$root=$PSScriptRoot\n$env:PYTHONPATH=Join-Path $root "math/readerplus/src"\n$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"\n$env:SEMSTATE_MATH_MODEL_DIR=Join-Path $root "math/semstate_math_lab/models/4b"\npython -m pytest (Join-Path $root "math/readerplus/tests") -q\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\nWrite-Host "Portable checks passed."\n''')
 wr(root/'run_smoke.ps1','''$ErrorActionPreference = "Stop"\n$root=$PSScriptRoot\n$model=Join-Path $root "math/semstate_math_lab/models/4b"\nif (-not (Test-Path (Join-Path $model "model.safetensors.index.json"))) { throw "Model not found. Use the full bundle or set SEMSTATE_MATH_MODEL_DIR." }\n$env:SEMSTATE_MATH_MODEL_DIR=$model\n$env:PYTHONPATH=Join-Path $root "math/readerplus/src"\n$env:PYTHONDONTWRITEBYTECODE="1"\nSet-Location $root\npython "math/readerplus/scripts/run_readerplus_1000.py" --limit 5 --mode independent --solution-max-tokens 1024 --output-jsonl "math/readerplus/reports/INDEPENDENT_1024_SMOKE.jsonl" --output-json "math/readerplus/reports/INDEPENDENT_1024_SMOKE.json"\n''')
 wr(root/'run_1000.ps1','''$ErrorActionPreference = "Stop"\n$root=$PSScriptRoot\n$model=Join-Path $root "math/semstate_math_lab/models/4b"\nif (-not (Test-Path (Join-Path $model "model.safetensors.index.json"))) { throw "Model not found. Use the full bundle or set SEMSTATE_MATH_MODEL_DIR." }\n$env:SEMSTATE_MATH_MODEL_DIR=$model\n$env:PYTHONPATH=Join-Path $root "math/readerplus/src"\n$env:PYTHONDONTWRITEBYTECODE="1"\nSet-Location $root\npython "math/readerplus/scripts/run_readerplus_1000.py" --mode independent --solution-max-tokens 1024 --output-jsonl "math/readerplus/reports/INDEPENDENT_1024_RUN.jsonl" --output-json "math/readerplus/reports/INDEPENDENT_1024_RUN.json"\n''')
 wr(root/'run_baseline_1000.ps1','''$ErrorActionPreference = "Stop"\n$root=$PSScriptRoot\n$model=Join-Path $root "math/semstate_math_lab/models/4b"\nif (-not (Test-Path (Join-Path $model "model.safetensors.index.json"))) { throw "Model not found." }\n$env:SEMSTATE_MATH_MODEL_DIR=$model\n$env:PYTHONPATH=Join-Path $root "math/readerplus/src"\nSet-Location $root\npython "math/readerplus/scripts/run_readerplus_1000.py" --mode baseline --solution-max-tokens 512 --output-jsonl "math/readerplus/reports/BASELINE_RUN.jsonl" --output-json "math/readerplus/reports/BASELINE_RUN.json"\n''')
 wr(root/'MODEL_SETUP.md','''# Qwen3.5-4B model\n\nThe full bundle contains `math/semstate_math_lab/models/4b`. For the light bundle, download Qwen/Qwen3.5-4B revision `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` or set `SEMSTATE_MATH_MODEL_DIR` to an existing local model directory. No API key is needed.\n''')
 wr(root/'VERSION.json','''{\n  "name": "ReaderPlus N-R-N Independent-1024",\n  "version": "v1.1-candidate",\n  "prompt": "independent_solve_no_reader_selected_answer",\n  "solution_max_tokens": 1024,\n  "fast_threshold": 0.40,\n  "conflict_threshold": 0.70,\n  "evaluation_1000": {"correct": 790, "accuracy": 0.79},\n  "status": "test-informed candidate; requires independent held-out confirmation"\n}\n''')
 wr(root/'README.md','''# ReaderPlus N-R-N Independent-1024\n\n这是 ReaderPlus 的 **Independent-1024 v1.1 candidate**：Reader 四顺序、候选标记、概率和 analysis 保持不变；slow path 的 Native 改为独立求解，不再被要求证明 Reader 已选答案，生成预算为 1024 tokens。\n\n## 运行\n\n```powershell\n.\\install.ps1\n.\\verify.ps1\n.\\run_smoke.ps1\n.\\run_1000.ps1\n```\n\n`run_1000.ps1` 使用 Independent-1024；`run_baseline_1000.ps1` 使用旧的 Reader-selected justification baseline。脚本支持断点续跑。\n\n## 数据与结果\n\n- 题库：MATH official test split。\n- 1,000 题：329 道来自 MATH-500 的严格干净子集，671 道来自 MATH test 其余题目。\n- 完整候选结果：790/1000 = 79.00%（基线 693/1000 = 69.30%）。\n- Fast path 415/548 = 75.73%；slow path 375/452 = 82.96%。\n- 题目是要求计算/推理的四选一最终答案题，不是分步证明评分。\n- 无外部 API、无 SymPy、无外部计算器。\n\n## 证据等级\n\n100 题 pilot 的 slow 结果被复用，prompt 和 1024-token 预算是在看到 pilot 后选定的，因此完整 1,000 题结果仍是 **test-informed candidate**。正式升级为稳定版本前，需要新的独立 held-out 复验。\n\n## 目录\n\n```text\nmath/readerplus/               代码、测试、配置、结果\nmath/semstate_math_lab/        Reader/Native runtime、checkpoint、数据、完整模型（full 包）\n```\n''')
 wr(root/'NO_API_KEYS.txt','This bundle intentionally contains no API keys.\n')
 wr(root/'LICENSE_NOTES.md','Qwen model license is included in the models/4b directory. MATH data source manifests are included. No API key is included.\n')
 if full:
  ct(MODEL_SRC,root/'math/semstate_math_lab/models/4b')
def main():
 OUTROOT.mkdir(parents=True,exist_ok=True)
 for root,full in [(LIGHT,False),(FULL,True)]:
  if root.exists(): raise SystemExit(f'refusing overwrite {root}')
  populate(root,full); print('built',root,flush=True)
if __name__=='__main__': main()
