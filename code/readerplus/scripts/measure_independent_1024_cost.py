
from __future__ import annotations
import json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from readerplus import NativeGenerator,ReaderV3
BASE=ROOT/'reports/READERPLUS_TEST_1000.json'; Q=ROOT.parent/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'; CAND=ROOT/'reports/READERPLUS_INDEPENDENT_1024_TEST_1000.json'; COST=ROOT/'reports/READERPLUS_INDEPENDENT_1024_COST.json'
def analysis_prompt(tok,question,cands):
 lines='\n'.join(f'{i+1}. ${c}$' for i,c in enumerate(cands)); prompt=(f'Problem: {question}\nOptions:\n{lines}\nGive 3-5 concise bullet points covering the key facts, constraints, and likely pitfalls. Do not choose a final option; only provide the basis for a decision.')
 batch=tok.apply_chat_template([{'role':'system','content':'You are a careful mathematical analyst. Provide decision basis, not the final choice.'},{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,return_tensors='pt',enable_thinking=False)
 return int(batch['input_ids'].shape[1])
def main():
 base=json.loads(BASE.read_text(encoding='utf-8')); cand=json.loads(CAND.read_text(encoding='utf-8')); rows={r['id']:r for r in (json.loads(x) for x in Q.read_text(encoding='utf-8').splitlines() if x.strip())}; gen=NativeGenerator(); tok=gen.native.tokenizer
 reader=ReaderV3(); reader_seconds=0.0
 for i,r in enumerate(base['records'],1):
  q=rows[r['id']]; t=time.perf_counter(); reader.score(q['question'],q['candidates'])
  if r['route']=='slow': reader.score(q['question'],q['candidates'],analysis=r.get('analysis') or '')
  reader_seconds+=time.perf_counter()-t
  if i%50==0: print(json.dumps({'reader_progress':i,'seconds':round(reader_seconds,1)}),flush=True)
 analysis_seconds=0.0; analysis_input=0; analysis_output=0; slow=0
 for r in base['records']:
  if r['route']!='slow': continue
  q=rows[r['id']]; slow+=1; analysis_input+=analysis_prompt(tok,q['question'],q['candidates']); analysis_output+=len(tok(r.get('analysis') or '',add_special_tokens=False,truncation=False)['input_ids'])
  gen.last_input_tokens=0; gen.last_generated_tokens=0; t=time.perf_counter(); gen.generate_analysis(q['question'],q['candidates'],max_new_tokens=96); analysis_seconds+=time.perf_counter()-t
  if slow%50==0: print(json.dumps({'analysis_progress':slow,'seconds':round(analysis_seconds,1)}),flush=True)
 cand_seconds=float(cand['seconds']); cand_input=int(cand['native_input_tokens']); cand_output=int(cand['native_generated_tokens']); reader_tokens=1226180; total_input=reader_tokens+analysis_input+cand_input; total_output=analysis_output+cand_output
 out={'count':1000,'reader':{'seconds':round(reader_seconds,3),'input_tokens':reader_tokens,'generated_tokens':0},'analysis':{'slow_count':slow,'seconds':round(analysis_seconds,3),'input_tokens':analysis_input,'generated_tokens':analysis_output},'independent_solution_and_fallback':{'seconds':round(cand_seconds,3),'input_tokens':cand_input,'generated_tokens':cand_output},'combined_reconstructed':{'seconds':round(reader_seconds+analysis_seconds+cand_seconds,3),'input_tokens':total_input,'generated_tokens':total_output,'total_tokens':total_input+total_output},'candidate_accuracy':cand['variant_accuracy'],'candidate_correct':cand['variant_correct'],'baseline_accuracy':cand['baseline_accuracy'],'baseline_correct':cand['baseline_correct'],'native':{'correct':389,'accuracy':0.389,'input_tokens':618148,'output_tokens':16000,'seconds':1229.893},'deepseek_single':{'correct':677,'accuracy':0.677,'input_tokens':512408,'output_tokens':5568,'seconds':326.812},'note':'Reader/analysis stages were re-run for timing; independent solution/fallback uses the saved candidate run. Total is reconstructed from stages, not one uninterrupted wall-clock run.'}
 COST.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(out,ensure_ascii=False,indent=2)); print('wrote',COST)
if __name__=='__main__':main()
