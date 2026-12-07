
from __future__ import annotations
import argparse,json,os,re,sys,time
from collections import Counter,defaultdict
from pathlib import Path
os.environ['SEMSTATE_MATH_IDLE_SECONDS']='0'
ROOT=Path(__file__).resolve().parents[1]
SEM=ROOT.parent/'semstate_math_lab'
sys.path.insert(0,str(SEM))
from demo.native_qwen import NATIVE
QUESTIONS=SEM/'data/normalized/math_test_strict_1000_numeric.jsonl'
OUT_JSONL=ROOT/'reports/NATIVE_4B_TEST_1000.jsonl'
OUT_JSON=ROOT/'reports/NATIVE_4B_TEST_1000.json'
ORDERS=[(0,1,2,3),(1,2,3,0),(2,3,0,1),(3,0,1,2)]

def parse_choice(text):
 m=re.search(r'\b([1-4])\b',text or '')
 return int(m.group(1))-1 if m else None

def choice(question,options):
 lines='\n'.join(f'{i+1}. ${c}$' for i,c in enumerate(options))
 prompt=f'Problem: {question}\nOptions:\n{lines}\nReturn only the option number (1-4). Do not explain.'
 with NATIVE.lock:
  batch=NATIVE.tokenizer.apply_chat_template([{'role':'system','content':'You are a careful mathematical assistant. Choose exactly one option. Return only its number.'},{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,return_tensors='pt',enable_thinking=False)
  enc=(batch['input_ids'] if hasattr(batch,'keys') else batch).to('cuda'); st=time.perf_counter()
  gen=NATIVE.model.generate(input_ids=enc,max_new_tokens=8,do_sample=False,pad_token_id=NATIVE.tokenizer.eos_token_id)
  out=gen[0,enc.shape[-1]:]; sec=time.perf_counter()-st; text=NATIVE.tokenizer.decode(out,skip_special_tokens=True).strip()
 return parse_choice(text),text,int(enc.shape[-1]),int(out.shape[-1]),sec

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--limit',type=int,default=0); args=ap.parse_args()
 rows=[json.loads(x) for x in QUESTIONS.read_text(encoding='utf-8').splitlines() if x.strip()]
 if args.limit: rows=rows[:args.limit]
 done=set()
 if OUT_JSONL.exists():
  for line in OUT_JSONL.read_text(encoding='utf-8').splitlines():
   if line.strip():
    try: done.add(json.loads(line)['id'])
    except Exception: pass
 NATIVE.load(); out=OUT_JSONL.open('a',encoding='utf-8'); started=time.perf_counter()
 for i,row in enumerate(rows,1):
  if row['id'] in done: continue
  votes=[]; order_results=[]
  for order in ORDERS:
   opts=[row['candidates'][j] for j in order]
   pred,raw,ti,to,sec=choice(row['question'],opts); orig=order[pred] if pred is not None else None
   if orig is not None: votes.append(orig)
   order_results.append({'order':order,'pred_index':orig,'raw':raw[:80],'input_tokens':ti,'generated_tokens':to,'seconds':round(sec,4)})
  if votes:
   cnt=Counter(votes); top=max(cnt.values()); winners=[k for k,v in cnt.items() if v==top]
   pred=winners[0] if len(winners)==1 else (order_results[0]['pred_index'] if order_results[0]['pred_index'] in winners else winners[0])
   unanimous=len(cnt)==1
  else: pred=None; unanimous=False
  rec={'id':row['id'],'subject':row['subject'],'gold_index':row['gold_index'],'pred_index':pred,'correct':pred==row['gold_index'],'votes':votes,'unanimous':unanimous,'orders':order_results,'input_tokens':sum(x['input_tokens'] for x in order_results),'generated_tokens':sum(x['generated_tokens'] for x in order_results),'seconds':round(sum(x['seconds'] for x in order_results),4)}
  out.write(json.dumps(rec,ensure_ascii=False)+'\n'); out.flush()
  if i%20==0 or i==len(rows): print(json.dumps({'progress':i,'total':len(rows),'elapsed_s':round(time.perf_counter()-started,1)}),flush=True)
 out.close(); records=[json.loads(x) for x in OUT_JSONL.read_text(encoding='utf-8').splitlines() if x.strip()]
 by=defaultdict(list)
 for r in records: by[r['subject']].append(r['correct'])
 summary={'task':'4B Native direct choice, strict 1,000 MATH test numeric four-choice, four cyclic orders','count':len(records),'correct':sum(int(r['correct']) for r in records),'accuracy':sum(int(r['correct']) for r in records)/len(records),'input_tokens':sum(r['input_tokens'] for r in records),'generated_tokens':sum(r['generated_tokens'] for r in records),'seconds':round(sum(r['seconds'] for r in records),3),'by_subject':{k:{'correct':sum(v),'count':len(v)} for k,v in sorted(by.items())},'records':records,'note':'Same local 4B backbone; no tools; greedy direct option choice.'}
 OUT_JSON.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:summary[k] for k in ('count','correct','accuracy','input_tokens','generated_tokens','seconds')},ensure_ascii=False,indent=2)); print('wrote',OUT_JSON)
if __name__=='__main__': main()
