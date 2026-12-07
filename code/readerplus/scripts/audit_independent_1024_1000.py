
from __future__ import annotations
import json,re
from collections import Counter,defaultdict
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'; C=R/'READERPLUS_INDEPENDENT_1024_TEST_1000.json'; B=R/'READERPLUS_TEST_1000.json'; P=R/'INDEPENDENT_PROMPT_100_1024.json'; Q=R.parents[1]/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'; DS=R/'DEEPSEEK_FLASH_41_TEST_1000.json'; NV=R/'NATIVE_4B_TEST_1000.json'; OUT=R/'INDEPENDENT_1024_RECHECK.json'
def parse_final(text):
 m=re.search(r'Final answer:\s*([1-4])',text or '',re.I); return int(m.group(1))-1 if m else None
def main():
 c=json.loads(C.read_text(encoding='utf-8')); b=json.loads(B.read_text(encoding='utf-8')); p=json.loads(P.read_text(encoding='utf-8')); ds=json.loads(DS.read_text(encoding='utf-8')); nv=json.loads(NV.read_text(encoding='utf-8')); q={r['id']:r for r in (json.loads(x) for x in Q.read_text(encoding='utf-8').splitlines() if x.strip())}
 rec=c['records']; bm={r['id']:r for r in b['records']}; pm={r['id']:r for r in p['records']}; dsm={r['id']:r for r in ds['records']}; nvm={r['id']:r for r in nv['records']}; qids=set(q); ids={r['id'] for r in rec}; issues=[]; slow=[]; fast=[]
 for r in rec:
  rid=r['id']
  if rid not in q: issues.append({'id':rid,'kind':'missing_question'}); continue
  gold=q[rid]['gold_index']
  if r.get('gold_index')!=gold: issues.append({'id':rid,'kind':'gold_mismatch'})
  final=r.get('variant_final_index')
  if not isinstance(final,int) or not (0<=final<4): issues.append({'id':rid,'kind':'invalid_final','value':final})
  if r.get('variant_correct')!=(final==gold): issues.append({'id':rid,'kind':'correct_flag_mismatch'})
  if r['route']=='fast':
   fast.append(r)
   if final!=r['baseline_final_index']: issues.append({'id':rid,'kind':'fast_final_changed'})
   if r.get('preloaded_pilot'): issues.append({'id':rid,'kind':'fast_preloaded_pilot'})
  elif r['route']=='slow':
   slow.append(r); rw={'answer_index':r['reader_with_index'],'confidence':r['reader_with_confidence']}; pre=rw['answer_index']; nf=r.get('native_final_index')
   parsed=parse_final(r.get('solution'))
   if nf!=parsed: issues.append({'id':rid,'kind':'native_final_parse_mismatch','reported':nf,'parsed':parsed})
   if nf is not None and nf!=pre and rw['confidence']<0.70: pre=nf
   fb=r.get('fallback_choice'); expected_applied=False
   if fb is not None and fb!=pre and rw['confidence']<0.70: expected_applied=True
   exp_final=fb if expected_applied else pre
   if r.get('fallback_applied')!=expected_applied: issues.append({'id':rid,'kind':'fallback_applied_mismatch','reported':r.get('fallback_applied'),'expected':expected_applied})
   if final!=exp_final: issues.append({'id':rid,'kind':'slow_final_mismatch','reported':final,'expected':exp_final})
   if not r.get('solution'): issues.append({'id':rid,'kind':'missing_solution'})
  else: issues.append({'id':rid,'kind':'unknown_route'})
 reused=[r for r in rec if r.get('preloaded_pilot')]; pilot_diffs=[]
 for r in reused:
  x=pm.get(r['id'])
  if not x: pilot_diffs.append({'id':r['id'],'kind':'missing_pilot'}); continue
  for k in ['variant_final_index','variant_correct','native_final_index','fallback_called','fallback_choice','fallback_applied']:
   if r.get(k)!=x.get(k): pilot_diffs.append({'id':r['id'],'kind':'pilot_field_mismatch','field':k})
 def pair(a,c):
  onlya=onlyb=both=neither=0
  for k in a:
   x=bool(a[k]); y=bool(c[k])
   if x and y: both+=1
   elif x: onlya+=1
   elif y: onlyb+=1
   else: neither+=1
  return {'only_a':onlya,'only_b':onlyb,'both':both,'neither':neither}
 cm={r['id']:bool(r['variant_correct']) for r in rec}; bmap={r['id']:bool(r['correct']) for r in bm.values()}; dmap={r['id']:bool(r['single_order_correct']) for r in dsm.values()}; nmap={r['id']:bool(r['correct']) for r in nvm.values()}
 pw={'candidate_vs_baseline':pair(cm,bmap),'candidate_vs_deepseek_single':pair(cm,dmap),'candidate_vs_native':pair(cm,nmap)}
 out={'date':'2026-10-21','count':len(rec),'unique_ids':len(ids),'ids_match_1000':ids==qids,'baseline_count':len(bm),'pilot_records_available':len(pm),'reused_pilot_records':len(reused),'fast_count':len(fast),'slow_count':len(slow),'candidate_correct':sum(int(r['variant_correct']) for r in rec),'candidate_accuracy':sum(int(r['variant_correct']) for r in rec)/len(rec),'baseline_correct':sum(int(r['correct']) for r in bm.values()),'baseline_accuracy':sum(int(r['correct']) for r in bm.values())/len(bm),'slow_parse_failures':sum(1 for r in slow if r['native_final_index'] is None),'fallback_called':sum(int(r['fallback_called']) for r in rec),'fallback_applied':sum(int(r['fallback_applied']) for r in rec),'pairwise':pw,'issues':issues,'pilot_diffs':pilot_diffs,'pass':not issues and not pilot_diffs and ids==qids and len(rec)==1000 and sum(int(r['variant_correct']) for r in rec)==790,'answer_meaning':'Correct means variant_final_index equals the published gold option index; intermediate derivation text is not graded.'}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(out,ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
