
from __future__ import annotations
import json,math
from collections import defaultdict
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'
RP=R/'READERPLUS_TEST_1000.json'; NATIVE=R/'NATIVE_4B_TEST_1000.json'; DS=R/'DEEPSEEK_FLASH_41_TEST_1000.json'; COST=R/'READERPLUS_TEST_1000_COST.json'; OUT=R/'THREE_MODEL_TEST_1000_SUMMARY.json'
def mcnemar(a,b):
 only_a=only_b=both=neither=0
 for k in a:
  x=bool(a[k]); y=bool(b[k])
  if x and y: both+=1
  elif x: only_a+=1
  elif y: only_b+=1
  else: neither+=1
 n=only_a+only_b; p=sum(math.comb(n,k) for k in range(n+1) if math.comb(n,k)<=math.comb(n,only_a))/(2**n) if n else 1.0
 return {'only_a':only_a,'only_b':only_b,'both':both,'neither':neither,'mcnemar_exact_p':p}
def main():
 rp=json.loads(RP.read_text(encoding='utf-8')); nv=json.loads(NATIVE.read_text(encoding='utf-8')); ds=json.loads(DS.read_text(encoding='utf-8')); cost=json.loads(COST.read_text(encoding='utf-8'))
 rp_map={r['id']:bool(r['correct']) for r in rp['records']}; nv_map={r['id']:bool(r['correct']) for r in nv['records']}; ds_map={r['id']:bool(r['vote_correct']) for r in ds['records']}; ds_single_map={r['id']:bool(r['single_order_correct']) for r in ds['records']}
 ids=set(rp_map); assert ids==set(nv_map)==set(ds_map) and len(ids)==1000
 sub=defaultdict(lambda:{'count':0,'readerplus':0,'native':0,'deepseek':0,'deepseek_single':0})
 for r in rp['records']:
  s=r['subject']; sub[s]['count']+=1; sub[s]['readerplus']+=int(rp_map[r['id']]); sub[s]['native']+=int(nv_map[r['id']]); sub[s]['deepseek']+=int(ds_map[r['id']]); sub[s]['deepseek_single']+=int(ds_single_map[r['id']])
 oracle=sum(int(rp_map[k] or ds_map[k]) for k in ids); oracle_single=sum(int(rp_map[k] or ds_single_map[k]) for k in ids)
 out={'task':'ReaderPlus vs 4B Native vs DeepSeek-V4.1-Flash, strict 1,000 MATH test numeric four-choice','count':1000,'models':{'readerplus':{'correct':rp['correct'],'accuracy':rp['accuracy'],'fast_correct':rp['fast_correct'],'fast_count':rp['fast_count'],'fast_accuracy':rp['fast_accuracy'],'slow_correct':rp['slow_correct'],'slow_count':rp['slow_count'],'slow_accuracy':rp['slow_accuracy'],'fallback_called':rp['fallback_called'],'fallback_applied':rp['fallback_applied'],'seconds':cost['combined']['seconds'],'input_tokens':cost['combined']['input_tokens'],'output_tokens':cost['combined']['generated_tokens'],'total_tokens':cost['combined']['total_tokens']},'native_4b':{'correct':nv['correct'],'accuracy':nv['accuracy'],'seconds':nv['seconds'],'input_tokens':nv['input_tokens'],'output_tokens':nv['generated_tokens'],'total_tokens':nv['input_tokens']+nv['generated_tokens']},'deepseek_flash_41':{'model_id':'deepseek-flash','model_name':'DeepSeek-V4.1-Flash-1017','single_order_correct':ds['single_order']['correct'],'single_order_accuracy':ds['single_order']['accuracy'],'four_order_correct':ds['four_order_vote']['correct'],'four_order_accuracy':ds['four_order_vote']['accuracy'],'seconds':ds['timing']['wall_seconds'],'workers':8,'input_tokens':ds['usage']['prompt_tokens'],'output_tokens':ds['usage']['completion_tokens'],'total_tokens':ds['usage']['total_tokens'],'unanimous':ds['four_order_vote']['unanimous']}},'pairwise':{'readerplus_vs_native':mcnemar(rp_map,nv_map),'deepseek_vs_native':mcnemar(ds_map,nv_map),'readerplus_vs_deepseek':mcnemar(rp_map,ds_map),'deepseek_single_vs_native':mcnemar(ds_single_map,nv_map),'readerplus_vs_deepseek_single':mcnemar(rp_map,ds_single_map)},'subject':dict(sorted(sub.items())),'oracle_union':{'readerplus_or_deepseek_correct':oracle,'accuracy':oracle/1000,'readerplus_or_deepseek_single_correct':oracle_single,'readerplus_or_deepseek_single_accuracy':oracle_single/1000},'leakage_audit':json.loads((R/'MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.json').read_text(encoding='utf-8')),'note':'Strict benchmark: exact train overlap 0 and template Jaccard >=0.80 excluded. DeepSeek timing uses 8 concurrent API workers.'}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:out[k] for k in ('count','models','pairwise','oracle_union')},ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
