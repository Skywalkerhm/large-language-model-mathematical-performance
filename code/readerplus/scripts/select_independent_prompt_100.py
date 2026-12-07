
from __future__ import annotations
import hashlib,json
from collections import Counter
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'; Q=R.parents[1]/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'; RP=R/'READERPLUS_TEST_1000.json'; DS=R/'DEEPSEEK_FLASH_41_TEST_1000.json'; OUT=R/'INDEPENDENT_PROMPT_100_SAMPLE.jsonl'; SUMMARY=R/'INDEPENDENT_PROMPT_100_SAMPLE.json'; SUBJECTS=['intermediate_algebra','counting_and_probability','number_theory','precalculus']; SEED='20261021'; PER=25
def main():
 rows={r['id']:r for r in (json.loads(x) for x in Q.read_text(encoding='utf-8').splitlines() if x.strip())}
 rp={r['id']:r for r in json.loads(RP.read_text(encoding='utf-8'))['records']}; ds={r['id']:r for r in json.loads(DS.read_text(encoding='utf-8'))['records']}
 selected=[]
 for subject in SUBJECTS:
  ids=[i for i,r in rows.items() if r['subject']==subject and i in rp]
  ids.sort(key=lambda i:hashlib.sha256((i+SEED).encode()).hexdigest())
  for i in ids[:PER]:
   q=rows[i]; base=rp[i]; d=ds[i]
   selected.append({'id':i,'subject':subject,'question':q['question'],'candidates':q['candidates'],'gold_index':q['gold_index'],'baseline_route':base['route'],'baseline_final_index':base['final_index'],'baseline_correct':base['correct'],'baseline_reader_no':base['reader_no'],'baseline_reader_with':base['reader_with'],'baseline_analysis':base.get('analysis'),'deepseek_single_correct':d['single_order_correct'],'deepseek_single_pred_index':d['single_order_pred_index']})
 if len(selected)!=100: raise RuntimeError(len(selected))
 OUT.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in selected),encoding='utf-8')
 by=Counter(r['subject'] for r in selected); slow=sum(r['baseline_route']=='slow' for r in selected)
 summary={'sample_size':len(selected),'seed':SEED,'selection':'deterministic hash within each specified subject; not selected by correctness or route','subjects':dict(by),'baseline_accuracy':sum(int(r['baseline_correct']) for r in selected)/len(selected),'baseline_correct':sum(int(r['baseline_correct']) for r in selected),'by_baseline_route':dict(Counter(r['baseline_route'] for r in selected)),'deepseek_single_accuracy':sum(int(r['deepseek_single_correct']) for r in selected)/len(selected),'deepseek_single_correct':sum(int(r['deepseek_single_correct']) for r in selected),'slow_questions_affected':slow,'output':str(OUT)}
 SUMMARY.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(summary,ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
