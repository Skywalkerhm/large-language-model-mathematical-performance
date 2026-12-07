
from __future__ import annotations
import json,math
from collections import Counter,defaultdict
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'; SEM=R.parents[1]/'semstate_math_lab'; EV=SEM/'reports/evaluation'
Q358=SEM/'data/normalized/math500_five_head_numeric.jsonl'; Q1000=SEM/'data/normalized/math_test_strict_1000_numeric.jsonl'
RP358=R/'READERPLUS_TEST_358_FINAL.json'; RP1000=R/'READERPLUS_TEST_1000.json'; NV358=EV/'MATH500_4B_READER_VS_NATIVE_4ORDER.json'; NV1000=R/'NATIVE_4B_TEST_1000.json'; DS358=EV/'MATH500_DEEPSEEK_CHAT_4ORDER.json'; DS1000=R/'DEEPSEEK_FLASH_41_TEST_1000.json'; S358=R/'THREE_MODEL_TEST_358_SUMMARY.json'; S1000=R/'THREE_MODEL_TEST_1000_SUMMARY.json'; OUT=R/'ACCURACY_RECHECK.json'
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def rows(p): return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
def majority(preds):
 vals=[p for p in preds if p is not None]
 if not vals: return None,False
 c=Counter(vals); top=max(c.values()); winners=[k for k,v in c.items() if v==top]
 pred=winners[0] if len(winners)==1 else (preds[0] if preds and preds[0] in winners else winners[0])
 return pred,len(c)==1
def recheck_readerplus(records, fast_threshold=0.40, conflict_threshold=0.70):
 issues=[]; route_counts=Counter(); correct=0; route_correct=defaultdict(int); fallback_calls=fallback_applied=0
 for r in records:
  route=r['route']; route_counts[route]+=1; expected='fast' if r['reader_no']['confidence']>=fast_threshold else 'slow'
  if route!=expected: issues.append({'id':r['id'],'kind':'route_mismatch','reported':route,'expected':expected})
  if route=='fast':
   final=r['reader_no']['answer_index']
   if r['final_index']!=final: issues.append({'id':r['id'],'kind':'fast_final_mismatch','reported':r['final_index'],'expected':final})
  else:
   rw=r['reader_with']; pre=rw['answer_index']; nf=r.get('native_final_index')
   if nf is not None and nf!=pre and rw['confidence']<conflict_threshold: pre=nf
   if r.get('pre_fallback_final_index')!=pre: issues.append({'id':r['id'],'kind':'pre_fallback_mismatch','reported':r.get('pre_fallback_final_index'),'expected':pre})
   final=pre
   if r.get('fallback_called'): fallback_calls+=1
   fb=r.get('fallback_choice')
   if fb is not None and fb!=final and rw['confidence']<conflict_threshold: final=fb; fallback_applied+=1
   if r.get('fallback_applied')!= (fb is not None and fb!=pre and rw['confidence']<conflict_threshold): issues.append({'id':r['id'],'kind':'fallback_applied_mismatch'})
   if r['final_index']!=final: issues.append({'id':r['id'],'kind':'slow_final_mismatch','reported':r['final_index'],'expected':final})
  ok=r['final_index']==r['gold_index']; correct+=int(ok); route_correct[route]+=int(ok)
  if r['correct']!=ok: issues.append({'id':r['id'],'kind':'correct_flag_mismatch'})
 return {'count':len(records),'correct':correct,'accuracy':correct/len(records),'route_counts':dict(route_counts),'route_correct':dict(route_correct),'route_accuracy':{k:route_correct[k]/route_counts[k] for k in route_counts},'fallback_calls':fallback_calls,'fallback_applied':fallback_applied,'issues':issues,'pass':not issues}
def recheck_native(records, dataset):
 issues=[]; correct=0
 for r in records:
  if dataset=='358': preds=[o.get('native_pred') for o in r['orders']]; votes=r.get('native_votes',[])
  else: preds=[o.get('pred_index') for o in r['orders']]; votes=r.get('votes',[])
  pred,unanimous=majority(preds)
  if preds and [p for p in preds if p is not None]!=votes: issues.append({'id':r['id'],'kind':'vote_list_mismatch','preds':preds,'votes':votes})
  if r.get('native_pred_index' if dataset=='358' else 'pred_index')!=pred: issues.append({'id':r['id'],'kind':'prediction_mismatch','reported':r.get('native_pred_index' if dataset=='358' else 'pred_index'),'expected':pred})
  if r.get('native_unanimous' if dataset=='358' else 'unanimous')!=unanimous: issues.append({'id':r['id'],'kind':'unanimous_mismatch'})
  ok=pred==r['gold_index']; correct+=int(ok)
  if r.get('native_correct' if dataset=='358' else 'correct')!=ok: issues.append({'id':r['id'],'kind':'correct_flag_mismatch'})
 return {'count':len(records),'correct':correct,'accuracy':correct/len(records),'unanimous':sum(1 for r in records if r.get('native_unanimous' if dataset=='358' else 'unanimous')),'issues':issues,'pass':not issues}
def recheck_deepseek(records, dataset):
 issues=[]; correct=0; single=0; order=Counter()
 for r in records:
  preds=[o.get('pred_index') for o in r['orders']]; votes=r.get('votes',[]); pred,unanimous=majority(preds)
  if [p for p in preds if p is not None]!=votes: issues.append({'id':r['id'],'kind':'vote_list_mismatch'})
  if r.get('vote_pred_index')!=pred: issues.append({'id':r['id'],'kind':'vote_prediction_mismatch','reported':r.get('vote_pred_index'),'expected':pred})
  if r.get('unanimous')!=unanimous: issues.append({'id':r['id'],'kind':'unanimous_mismatch'})
  ok=pred==r['gold_index']; correct+=int(ok)
  if r.get('vote_correct')!=ok: issues.append({'id':r['id'],'kind':'vote_correct_mismatch'})
  p0=preds[0] if preds else None; s_ok=p0==r['gold_index']; single+=int(s_ok)
  if r.get('single_order_pred_index')!=p0: issues.append({'id':r['id'],'kind':'single_prediction_mismatch'})
  if r.get('single_order_correct')!=s_ok: issues.append({'id':r['id'],'kind':'single_correct_mismatch'})
  for i,p in enumerate(preds): order[str(i)]+=int(p==r['gold_index'])
 return {'count':len(records),'four_order_correct':correct,'four_order_accuracy':correct/len(records),'single_correct':single,'single_accuracy':single/len(records),'per_order_correct':dict(order),'issues':issues,'pass':not issues}
def check_dataset(qrows, maps):
 ids={r['id'] for r in qrows}; issues=[]
 for name,m in maps.items():
  if set(m)!=ids: issues.append({'model':name,'kind':'id_set_mismatch','missing':len(ids-set(m)),'extra':len(set(m)-ids)})
  for r in m.values():
   q=next((x for x in qrows if x['id']==r['id']),None)
   if q and r.get('gold_index')!=q['gold_index']: issues.append({'model':name,'id':r['id'],'kind':'gold_mismatch'})
 return {'count':len(qrows),'unique_ids':len(ids),'issues':issues,'pass':not issues}

def pairwise(a,b):
    only_a=only_b=both=neither=0
    for k in a:
        x=bool(a[k]); y=bool(b[k])
        if x and y: both+=1
        elif x: only_a+=1
        elif y: only_b+=1
        else: neither+=1
    n=only_a+only_b
    p=sum(math.comb(n,k) for k in range(n+1) if math.comb(n,k)<=math.comb(n,only_a))/(2**n) if n else 1.0
    return {'only_a':only_a,'only_b':only_b,'both':both,'neither':neither,'mcnemar_exact_p':p}

def main():
 q358=rows(Q358); q1000=rows(Q1000); rp358=load(RP358); rp1000=load(RP1000); nv358=load(NV358); nv1000=load(NV1000); ds358=load(DS358); ds1000=load(DS1000); s358=load(S358); s1000=load(S1000)
 r358=recheck_readerplus(rp358['records']); r1000=recheck_readerplus(rp1000['records']); n358=recheck_native(nv358['records'],'358'); n1000=recheck_native(nv1000['records'],'1000'); d358=recheck_deepseek(ds358['records'],'358'); d1000=recheck_deepseek(ds1000['records'],'1000')
 maps358={'readerplus':{r['id']:r for r in rp358['records']},'native':{r['id']:r for r in nv358['records']},'deepseek':{r['id']:r for r in ds358['records']}}
 maps1000={'readerplus':{r['id']:r for r in rp1000['records']},'native':{r['id']:r for r in nv1000['records']},'deepseek':{r['id']:r for r in ds1000['records']}}
 i358=check_dataset(q358,maps358); i1000=check_dataset(q1000,maps1000)
 rp358_map={k:bool(v['correct']) for k,v in maps358['readerplus'].items()}; nv358_map={k:bool(v['native_correct']) for k,v in maps358['native'].items()}; ds358_map={k:bool(v['vote_correct']) for k,v in maps358['deepseek'].items()}
 rp1000_map={k:bool(v['correct']) for k,v in maps1000['readerplus'].items()}; nv1000_map={k:bool(v['correct']) for k,v in maps1000['native'].items()}; ds1000_map={k:bool(v['vote_correct']) for k,v in maps1000['deepseek'].items()}
 pw358={'readerplus_vs_native':pairwise(rp358_map,nv358_map),'deepseek_vs_native':pairwise(ds358_map,nv358_map),'readerplus_vs_deepseek':pairwise(rp358_map,ds358_map)}
 pw1000={'readerplus_vs_native':pairwise(rp1000_map,nv1000_map),'deepseek_vs_native':pairwise(ds1000_map,nv1000_map),'readerplus_vs_deepseek':pairwise(rp1000_map,ds1000_map)}
 # summary reconciliation
 def cmp(actual,reported,label,out):
  ok=abs(actual-reported)<1e-12; out.append({'field':label,'recomputed':actual,'reported':reported,'pass':ok}); return ok
 checks358=[]; checks1000=[]
 cmp(r358['correct'],s358['models']['readerplus']['correct'],'readerplus.correct',checks358); cmp(r358['accuracy'],s358['models']['readerplus']['accuracy'],'readerplus.accuracy',checks358); cmp(n358['correct'],s358['models']['native_4b']['correct'],'native.correct',checks358); cmp(n358['accuracy'],s358['models']['native_4b']['accuracy'],'native.accuracy',checks358); cmp(d358['four_order_correct'],s358['models']['deepseek_flash_41']['four_order_correct'],'deepseek.correct',checks358); cmp(d358['four_order_accuracy'],s358['models']['deepseek_flash_41']['four_order_accuracy'],'deepseek.accuracy',checks358); cmp(d358['single_correct'],s358['models']['deepseek_flash_41']['single_order_correct'],'deepseek.single_correct',checks358)
 cmp(r1000['correct'],s1000['models']['readerplus']['correct'],'readerplus.correct',checks1000); cmp(r1000['accuracy'],s1000['models']['readerplus']['accuracy'],'readerplus.accuracy',checks1000); cmp(n1000['correct'],s1000['models']['native_4b']['correct'],'native.correct',checks1000); cmp(n1000['accuracy'],s1000['models']['native_4b']['accuracy'],'native.accuracy',checks1000); cmp(d1000['four_order_correct'],s1000['models']['deepseek_flash_41']['four_order_correct'],'deepseek.correct',checks1000); cmp(d1000['four_order_accuracy'],s1000['models']['deepseek_flash_41']['four_order_accuracy'],'deepseek.accuracy',checks1000); cmp(d1000['single_correct'],s1000['models']['deepseek_flash_41']['single_order_correct'],'deepseek.single_correct',checks1000)
 # fallback and pairwise summary checks
 checks358.extend([{'field':'readerplus.fallback_called','recomputed':r358['fallback_calls'],'reported':rp358['fallback']['called'],'pass':r358['fallback_calls']==rp358['fallback']['called']},{'field':'readerplus.fallback_applied','recomputed':r358['fallback_applied'],'reported':rp358['fallback']['applied'],'pass':r358['fallback_applied']==rp358['fallback']['applied']}])
 checks1000.extend([{'field':'readerplus.fallback_called','recomputed':r1000['fallback_calls'],'reported':s1000['models']['readerplus']['fallback_called'],'pass':r1000['fallback_calls']==s1000['models']['readerplus']['fallback_called']},{'field':'readerplus.fallback_applied','recomputed':r1000['fallback_applied'],'reported':s1000['models']['readerplus']['fallback_applied'],'pass':r1000['fallback_applied']==s1000['models']['readerplus']['fallback_applied']}])
 for key,vals in pw358.items():
  rep=s358['pairwise'][key]; checks358.append({'field':'pairwise.'+key,'recomputed':vals,'reported':rep,'pass':vals==rep})
 for key,vals in pw1000.items():
  rep=s1000['pairwise'][key]; checks1000.append({'field':'pairwise.'+key,'recomputed':vals,'reported':rep,'pass':vals==rep})
 # compare reused 358 records on common 329 questions
 oldmap={r['id']:r for r in rp358['records']}; newmap={r['id']:r for r in rp1000['records']}; common=set(oldmap)&set(newmap)
 reused_diff=[{'id':i,'old':oldmap[i]['correct'],'new':newmap[i]['correct'],'old_final':oldmap[i]['final_index'],'new_final':newmap[i]['final_index']} for i in sorted(common) if (oldmap[i]['correct'],oldmap[i]['final_index'])!=(newmap[i]['correct'],newmap[i]['final_index'])]
 out={'date':'2026-10-21','358':{'dataset':i358,'readerplus':r358,'native':n358,'deepseek':d358,'pairwise':pw358,'summary_checks':checks358,'summary_pass':all(x['pass'] for x in checks358)},'1000':{'dataset':i1000,'readerplus':r1000,'native':n1000,'deepseek':d1000,'pairwise':pw1000,'summary_checks':checks1000,'summary_pass':all(x['pass'] for x in checks1000)},'common_358_1000':{'count':len(common),'different_records':len(reused_diff),'differences':reused_diff[:50]},'verdict':{'358_all_pass':all([i358['pass'],r358['pass'],n358['pass'],d358['pass'],all(x['pass'] for x in checks358)]),'1000_all_pass':all([i1000['pass'],r1000['pass'],n1000['pass'],d1000['pass'],all(x['pass'] for x in checks1000)])}}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'358':{'readerplus':{k:r358[k] for k in ('correct','accuracy','route_counts','route_correct','fallback_calls','fallback_applied','pass')},'native':{k:n358[k] for k in ('correct','accuracy','unanimous','pass')},'deepseek':{k:d358[k] for k in ('four_order_correct','four_order_accuracy','single_correct','single_accuracy','pass')},'dataset_pass':i358['pass'],'summary_pass':all(x['pass'] for x in checks358)},'1000':{'readerplus':{k:r1000[k] for k in ('correct','accuracy','route_counts','route_correct','fallback_calls','fallback_applied','pass')},'native':{k:n1000[k] for k in ('correct','accuracy','unanimous','pass')},'deepseek':{k:d1000[k] for k in ('four_order_correct','four_order_accuracy','single_correct','single_accuracy','pass')},'dataset_pass':i1000['pass'],'summary_pass':all(x['pass'] for x in checks1000)},'common':{'count':len(common),'different':len(reused_diff)},'verdict':out['verdict']},ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
