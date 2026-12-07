
from __future__ import annotations
import json,re,sys,time
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from readerplus import NativeGenerator
from readerplus.generator import parse_option
BASE=ROOT/'reports/READERPLUS_TEST_1000.json'; QSOURCE=ROOT.parent/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'; PILOT=ROOT/'reports/INDEPENDENT_PROMPT_100_1024.json'; OUTL=ROOT/'reports/READERPLUS_INDEPENDENT_1024_TEST_1000.jsonl'; OUT=ROOT/'reports/READERPLUS_INDEPENDENT_1024_TEST_1000.json'; CONFLICT=0.70; SOLUTION_TOKENS=1024
def parse_final(text):
 m=re.search(r'Final answer:\s*([1-4])',text or '',re.I); return int(m.group(1))-1 if m else None
def main():
 base=json.loads(BASE.read_text(encoding='utf-8'))['records']; qmap={r['id']:r for r in (json.loads(x) for x in QSOURCE.read_text(encoding='utf-8').splitlines() if x.strip())}; pilot={r['id']:r for r in json.loads(PILOT.read_text(encoding='utf-8'))['records']}; done=set()
 if OUTL.exists():
  for line in OUTL.read_text(encoding='utf-8').splitlines():
   if line.strip():
    try: done.add(json.loads(line)['id'])
    except Exception: pass
 gen=NativeGenerator(); out=OUTL.open('a',encoding='utf-8'); started=time.perf_counter()
 for i,row in enumerate(base,1):
  if row['id'] in done: continue
  st=time.perf_counter(); gen.last_input_tokens=0; gen.last_generated_tokens=0
  base_correct=bool(row['correct'])
  if row['route']=='fast':
   rec={'id':row['id'],'subject':row['subject'],'gold_index':row['gold_index'],'route':'fast','baseline_route':'fast','baseline_final_index':row['final_index'],'baseline_correct':base_correct,'variant_final_index':row['final_index'],'variant_correct':base_correct,'changed':False,'native_final_index':None,'conflict':False,'fallback_called':False,'fallback_choice':None,'fallback_applied':False,'solution':None,'seconds':0.0,'native_input_tokens':0,'native_generated_tokens':0,'preloaded_pilot':False}
  elif row['id'] in pilot:
   pr=pilot[row['id']]
   rec={'id':row['id'],'subject':row['subject'],'gold_index':row['gold_index'],'route':'slow','baseline_route':'slow','baseline_final_index':row['final_index'],'baseline_correct':base_correct,'variant_final_index':pr['variant_final_index'],'variant_correct':pr['variant_correct'],'changed':pr['changed'],'native_final_index':pr['native_final_index'],'conflict':pr['conflict'],'fallback_called':pr['fallback_called'],'fallback_choice':pr['fallback_choice'],'fallback_applied':pr['fallback_applied'],'reader_with_index':pr['reader_with_index'],'reader_with_confidence':pr['reader_with_confidence'],'solution':pr['solution'],'seconds':pr['seconds'],'native_input_tokens':pr['native_input_tokens'],'native_generated_tokens':pr['native_generated_tokens'],'preloaded_pilot':True}
  else:
   qrow=qmap[row['id']]; solution=gen.generate_independent_solution(qrow['question'],qrow['candidates'],analysis=row.get('analysis') or '',max_new_tokens=SOLUTION_TOKENS)
   nf=parse_final(solution); rw=row['reader_with']; current=rw['answer_index']; conflict=nf is not None and nf!=current; pre=current
   if conflict and rw['confidence']<CONFLICT: pre=nf
   fb=None; applied=False; final=pre
   if nf is None:
    fbraw=gen.generate_choice_from_solution(qrow['question'],qrow['candidates'],solution); fb=parse_option(fbraw)
    if fb is not None and fb!=final and rw['confidence']<CONFLICT: final=fb; applied=True
   rec={'id':row['id'],'subject':row['subject'],'gold_index':row['gold_index'],'route':'slow','baseline_route':'slow','baseline_final_index':row['final_index'],'baseline_correct':base_correct,'variant_final_index':final,'variant_correct':final==row['gold_index'],'changed':final!=row['final_index'],'native_final_index':nf,'conflict':conflict,'fallback_called':nf is None,'fallback_choice':fb,'fallback_applied':applied,'reader_with_index':current,'reader_with_confidence':rw['confidence'],'solution':solution,'seconds':round(time.perf_counter()-st,3),'native_input_tokens':gen.last_input_tokens,'native_generated_tokens':gen.last_generated_tokens,'preloaded_pilot':False,'question':qrow['question'],'candidates':qrow['candidates']}
  out.write(json.dumps(rec,ensure_ascii=False)+'\n'); out.flush()
  if i%10==0 or i==len(base): print(json.dumps({'progress':i,'total':len(base),'elapsed_s':round(time.perf_counter()-started,1)}),flush=True)
 out.close(); records=[json.loads(x) for x in OUTL.read_text(encoding='utf-8').splitlines() if x.strip()]
 by=defaultdict(list)
 for r in records: by[r['route']].append(r)
 summary={'task':'ReaderPlus N-R-N Independent-1024 full 1,000-question validation run','count':len(records),'baseline_correct':sum(int(r['baseline_correct']) for r in records),'baseline_accuracy':sum(int(r['baseline_correct']) for r in records)/len(records),'variant_correct':sum(int(r['variant_correct']) for r in records),'variant_accuracy':sum(int(r['variant_correct']) for r in records)/len(records),'delta_correct':sum(int(r['variant_correct'])-int(r['baseline_correct']) for r in records),'by_route':{k:{'count':len(v),'baseline_correct':sum(int(r['baseline_correct']) for r in v),'variant_correct':sum(int(r['variant_correct']) for r in v),'baseline_accuracy':sum(int(r['baseline_correct']) for r in v)/len(v),'variant_accuracy':sum(int(r['variant_correct']) for r in v)/len(v)} for k,v in by.items()},'slow_parse_failures':sum(1 for r in records if r['route']=='slow' and r['native_final_index'] is None),'fallback_called':sum(int(r['fallback_called']) for r in records),'fallback_applied':sum(int(r['fallback_applied']) for r in records),'changed_records':sum(int(r['changed']) for r in records),'changed_correct':sum(int(r['variant_correct']) for r in records if r['changed']),'changed_wrong':sum(int(not r['variant_correct']) for r in records if r['changed']),'native_generated_tokens':sum(r['native_generated_tokens'] for r in records),'native_input_tokens':sum(r['native_input_tokens'] for r in records),'seconds':round(sum(r['seconds'] for r in records),3),'preloaded_pilot_records':sum(int(r['preloaded_pilot']) for r in records),'config':{'prompt':'independent_solve_no_reader_selected_answer','solution_max_tokens':SOLUTION_TOKENS,'conflict_threshold':CONFLICT},'records':records,'note':'Reader routing/probabilities/analysis fixed from the baseline 1,000 run; only slow-path Native solution prompt and budget changed. The 100-question pilot records are reused.'}
 OUT.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:summary[k] for k in ('count','baseline_correct','baseline_accuracy','variant_correct','variant_accuracy','delta_correct','by_route','slow_parse_failures','fallback_called','fallback_applied','changed_records','changed_correct','changed_wrong','native_generated_tokens','native_input_tokens','seconds','preloaded_pilot_records')},ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__': main()
