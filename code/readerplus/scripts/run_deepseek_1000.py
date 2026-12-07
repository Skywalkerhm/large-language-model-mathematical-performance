
from __future__ import annotations
import argparse,json,re,time
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1]
SEM=ROOT.parent/'semstate_math_lab'
QUESTIONS=SEM/'data/normalized/math_test_strict_1000_numeric.jsonl'
KEYFILE=ROOT.parent/'key.rtf'
OUT_JSONL=ROOT/'reports/DEEPSEEK_FLASH_41_TEST_1000.jsonl'
OUT_JSON=ROOT/'reports/DEEPSEEK_FLASH_41_TEST_1000.json'
URL='https://api.deepseek.com/chat/completions'; MODEL='deepseek-chat'; ORDERS=[(0,1,2,3),(1,2,3,0),(2,3,0,1),(3,0,1,2)]

def read_key():
 raw=KEYFILE.read_text(encoding='utf-8',errors='replace'); m=re.search(r'sk-[A-Za-z0-9]{32}',raw)
 if not m: raise SystemExit('DeepSeek key not found')
 return m.group(0)

def parse_choice(text):
 m=re.search(r'\b([1-4])\b',text or ''); return int(m.group(1))-1 if m else None

def call_api(key,question,options):
 lines='\n'.join(f'{i+1}. ${c}$' for i,c in enumerate(options))
 payload={'model':MODEL,'messages':[{'role':'system','content':'You are a careful mathematical assistant. Choose exactly one option. Return only its number.'},{'role':'user','content':f'Problem: {question}\nOptions:\n{lines}\nReturn only the option number (1-4). Do not explain.'}],'temperature':0,'max_tokens':8,'stream':False}
 headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'}; last=None
 for attempt in range(6):
  try:
   st=time.perf_counter(); r=requests.post(URL,headers=headers,json=payload,timeout=90); latency=time.perf_counter()-st
   if r.status_code==429 or 500<=r.status_code<600:
    last=f'HTTP {r.status_code}: {r.text[:160]}'; time.sleep(min(30,2**attempt+1)); continue
   r.raise_for_status(); body=r.json(); ch=body['choices'][0]; text=(ch.get('message') or {}).get('content') or ''; u=body.get('usage') or {}
   return {'ok':True,'content':text,'pred':parse_choice(text),'model':body.get('model'),'finish_reason':ch.get('finish_reason'),'prompt_tokens':int(u.get('prompt_tokens') or 0),'completion_tokens':int(u.get('completion_tokens') or 0),'total_tokens':int(u.get('total_tokens') or 0),'latency':latency,'attempts':attempt+1}
  except Exception as e:
   last=f'{type(e).__name__}: {e}'; time.sleep(min(30,2**attempt+1))
 return {'ok':False,'error':last,'pred':None,'content':'','model':None,'prompt_tokens':0,'completion_tokens':0,'total_tokens':0,'latency':0.0,'attempts':6}

def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--limit',type=int,default=0); args=ap.parse_args()
 rows=[json.loads(x) for x in QUESTIONS.read_text(encoding='utf-8').splitlines() if x.strip()]
 if args.limit: rows=rows[:args.limit]
 done={}
 if OUT_JSONL.exists():
  for line in OUT_JSONL.read_text(encoding='utf-8').splitlines():
   if line.strip():
    try:
     r=json.loads(line); done[r['id']]=r
    except Exception: pass
 pending=[r for r in rows if r['id'] not in done]
 key=read_key(); jobs=[]; byq=defaultdict(dict)
 for row in pending:
  for oi,order in enumerate(ORDERS):
   opts=[row['candidates'][j] for j in order]
   jobs.append((row,oi,order,opts))
 print(json.dumps({'questions_total':len(rows),'questions_done':len(done),'calls_pending':len(jobs),'workers':8,'model':MODEL}),flush=True)
 started=time.perf_counter(); out=OUT_JSONL.open('a',encoding='utf-8')
 with ThreadPoolExecutor(max_workers=8) as pool:
  fs={pool.submit(call_api,key,row['question'],opts):(row['id'],oi,order) for row,oi,order,opts in jobs}
  finished=0
  for fut in as_completed(fs):
   qid,oi,order=fs[fut]; byq[qid][oi]=(order,fut.result()); finished+=1
   if finished%40==0 or finished==len(jobs): print(json.dumps({'calls_done':finished,'calls_total':len(jobs),'elapsed_s':round(time.perf_counter()-started,1)}),flush=True)
 # Write completed questions in original order.
 rowmap={r['id']:r for r in pending}
 newly=[]
 for row in pending:
  if len(byq[row['id']])!=4: continue
  order_results=[]; votes=[]
  for oi,order in enumerate(ORDERS):
   _,res=byq[row['id']][oi]; pred=order[res['pred']] if res['pred'] is not None else None
   if pred is not None: votes.append(pred)
   order_results.append({'order':order,'pred_index':pred,'raw':res['content'][:80],'ok':res['ok'],'model':res['model'],'finish_reason':res['finish_reason'],'prompt_tokens':res['prompt_tokens'],'completion_tokens':res['completion_tokens'],'latency':round(res['latency'],4),'error':res.get('error')})
  if votes:
   cnt=Counter(votes); top=max(cnt.values()); winners=[k for k,v in cnt.items() if v==top]
   pred=winners[0] if len(winners)==1 else (order_results[0]['pred_index'] if order_results[0]['pred_index'] in winners else winners[0]); unanimous=len(cnt)==1
  else: pred=None; unanimous=False
  rec={'id':row['id'],'subject':row['subject'],'gold_index':row['gold_index'],'single_order_pred_index':order_results[0]['pred_index'],'single_order_correct':order_results[0]['pred_index']==row['gold_index'],'vote_pred_index':pred,'vote_correct':pred==row['gold_index'],'votes':votes,'unanimous':unanimous,'orders':order_results}; newly.append(rec); out.write(json.dumps(rec,ensure_ascii=False)+'\n'); out.flush()
 out.close(); records=list(done.values())+newly
 # Ensure one record per ID.
 records={r['id']:r for r in records}; records=[records[r['id']] for r in rows if r['id'] in records]
 by=defaultdict(list); bysingle=defaultdict(list)
 for r in records: by[r['subject']].append(r['vote_correct']); bysingle[r['subject']].append(r['single_order_correct'])
 usage={'prompt_tokens':sum(o['prompt_tokens'] for r in records for o in r['orders']),'completion_tokens':sum(o['completion_tokens'] for r in records for o in r['orders']),'total_tokens':sum(o['prompt_tokens']+o['completion_tokens'] for r in records for o in r['orders'])}
 summary={'task':'DeepSeek-V4.1-Flash direct API, strict 1,000 MATH test numeric four-choice, no tools','requested_model':MODEL,'actual_models':sorted({o['model'] for r in records for o in r['orders'] if o['model']}),'count':len(records),'single_order':{'correct':sum(int(r['single_order_correct']) for r in records),'accuracy':sum(int(r['single_order_correct']) for r in records)/len(records),'by_subject':{k:{'correct':sum(v),'count':len(v)} for k,v in sorted(bysingle.items())}},'four_order_vote':{'correct':sum(int(r['vote_correct']) for r in records),'accuracy':sum(int(r['vote_correct']) for r in records)/len(records),'unanimous':sum(int(r['unanimous']) for r in records),'by_subject':{k:{'correct':sum(v),'count':len(v)} for k,v in sorted(by.items())}},'usage':usage,'timing':{'wall_seconds':round(time.perf_counter()-started,3),'calls_pending':len(jobs),'workers':8},'records':records,'note':'Four cyclic orders; majority vote; ties use order-0 choice. Strict benchmark excludes exact and >=0.80 template overlap with Reader training.'}
 OUT_JSON.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:summary[k] for k in ('requested_model','actual_models','count','single_order','four_order_vote','usage','timing')},ensure_ascii=False,indent=2)); print('wrote',OUT_JSON)
if __name__=='__main__': main()
