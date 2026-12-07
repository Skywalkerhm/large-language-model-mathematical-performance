
from __future__ import annotations
import argparse,json,re,sys,time
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from readerplus import NativeGenerator,ReaderV3
from readerplus.generator import parse_option

QUESTIONS=ROOT.parent/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'
OUT_JSONL=ROOT/'reports/READERPLUS_TEST_1000.jsonl'
OUT_JSON=ROOT/'reports/READERPLUS_TEST_1000.json'
FAST=0.40; CONFLICT=0.70; ANALYSIS=96; SOLUTION=512

def parse_final(text):
 m=re.search(r'Final answer:\s*([1-4])',text or '',re.I)
 return int(m.group(1))-1 if m else None

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--limit',type=int,default=0); ap.add_argument('--output-jsonl',type=str,default=str(OUT_JSONL)); ap.add_argument('--output-json',type=str,default=str(OUT_JSON)); ap.add_argument('--mode',choices=['baseline','independent'],default='baseline'); ap.add_argument('--solution-max-tokens',type=int,default=SOLUTION)
 args=ap.parse_args(); outj=Path(args.output_jsonl); outjson=Path(args.output_json); solution_tokens=args.solution_max_tokens
 rows=[json.loads(x) for x in QUESTIONS.read_text(encoding='utf-8').splitlines() if x.strip()]
 if args.limit: rows=rows[:args.limit]
 done=set()
 if outj.exists():
  for line in outj.read_text(encoding='utf-8').splitlines():
   if line.strip():
    try: done.add(json.loads(line)['id'])
    except Exception: pass
 reader=ReaderV3(); gen=NativeGenerator(); started=time.perf_counter(); out=outj.open('a',encoding='utf-8')
 for i,row in enumerate(rows,1):
  if row['id'] in done: continue
  cands=row['candidates']; gold=int(row['gold_index']); st=time.perf_counter(); gen.last_generated_tokens=0; gen.last_input_tokens=0
  no=reader.score(row['question'],cands)
  if no.confidence>=FAST:
   record={'id':row['id'],'subject':row['subject'],'gold_index':gold,'route':'fast','reader_no':{'answer_index':no.answer_index,'confidence':no.confidence,'margin':no.margin,'probabilities':no.probabilities},'reader_with':None,'analysis':None,'solution':None,'native_final_index':None,'conflict':False,'corrected':False,'pre_fallback_final_index':no.answer_index,'fallback_called':False,'fallback_choice':None,'fallback_raw':None,'fallback_applied':False,'final_index':no.answer_index,'correct':no.answer_index==gold,'native_generated_tokens':0,'native_input_tokens':0,'seconds':round(time.perf_counter()-st,3),'prompt_mode':args.mode,'solution_max_tokens':solution_tokens}
  else:
   analysis=gen.generate_analysis(row['question'],cands,max_new_tokens=ANALYSIS)
   witha=reader.score(row['question'],cands,analysis=analysis)
   solution=(gen.generate_independent_solution(row['question'],cands,analysis=analysis,max_new_tokens=solution_tokens) if args.mode=='independent' else gen.generate_solution(row['question'],cands,witha.answer_index,analysis,max_new_tokens=solution_tokens))
   nf=parse_final(solution); conflict=nf is not None and nf!=witha.answer_index; pre=witha.answer_index; corrected=False
   if conflict and witha.confidence<CONFLICT: pre=nf; corrected=True
   fb=None; raw=None; applied=False; final=pre
   if nf is None:
    raw=gen.generate_choice_from_solution(row['question'],cands,solution); fb=parse_option(raw)
    if fb is not None and fb!=final and witha.confidence<CONFLICT:
     final=fb; applied=True
   record={'id':row['id'],'subject':row['subject'],'gold_index':gold,'route':'slow','reader_no':{'answer_index':no.answer_index,'confidence':no.confidence,'margin':no.margin,'probabilities':no.probabilities},'reader_with':{'answer_index':witha.answer_index,'confidence':witha.confidence,'margin':witha.margin,'probabilities':witha.probabilities},'analysis':analysis,'solution':solution,'native_final_index':nf,'conflict':conflict,'corrected':corrected,'pre_fallback_final_index':pre,'fallback_called':nf is None,'fallback_choice':fb,'fallback_raw':raw,'fallback_applied':applied,'final_index':final,'correct':final==gold,'native_generated_tokens':gen.last_generated_tokens,'native_input_tokens':gen.last_input_tokens,'seconds':round(time.perf_counter()-st,3),'prompt_mode':args.mode,'solution_max_tokens':solution_tokens}
  out.write(json.dumps(record,ensure_ascii=False)+'\n'); out.flush()
  if i%10==0 or i==len(rows): print(json.dumps({'progress':i,'total':len(rows),'elapsed_s':round(time.perf_counter()-started,1)}),flush=True)
 out.close(); records=[json.loads(x) for x in outj.read_text(encoding='utf-8').splitlines() if x.strip()]
 by=defaultdict(list)
 for r in records: by[r['route']].append(r)
 summary={'task':'ReaderPlus N-R-N + partial-solution fallback on strict 1,000 MATH test numeric four-choice','count':len(records),'fast_count':len(by['fast']),'slow_count':len(by['slow']),'correct':sum(int(r['correct']) for r in records),'accuracy':sum(int(r['correct']) for r in records)/len(records),'fast_correct':sum(int(r['correct']) for r in by['fast']),'fast_accuracy':sum(int(r['correct']) for r in by['fast'])/max(1,len(by['fast'])),'slow_correct':sum(int(r['correct']) for r in by['slow']),'slow_accuracy':sum(int(r['correct']) for r in by['slow'])/max(1,len(by['slow'])),'fallback_called':sum(int(r['fallback_called']) for r in records),'fallback_applied':sum(int(r['fallback_applied']) for r in records),'native_generated_tokens':sum(r['native_generated_tokens'] for r in records),'native_input_tokens':sum(r['native_input_tokens'] for r in records),'seconds':round(sum(r['seconds'] for r in records),3),'config':{'fast_threshold':FAST,'conflict_threshold':CONFLICT,'analysis_max_tokens':ANALYSIS,'solution_max_tokens':solution_tokens,'prompt_mode':args.mode},'records':records,'note':'Strict-clean benchmark; exact train overlap zero and template Jaccard >=0.80 excluded. ReaderPlus policy unchanged from 358 evaluation.'}
 outjson.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:summary[k] for k in ('count','fast_count','slow_count','correct','accuracy','fast_correct','fast_accuracy','slow_correct','slow_accuracy','fallback_called','fallback_applied','native_generated_tokens','native_input_tokens','seconds')},ensure_ascii=False,indent=2)); print('wrote',outjson)
if __name__=='__main__': main()
