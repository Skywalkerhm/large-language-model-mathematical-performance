
from __future__ import annotations
import json,math
from collections import defaultdict
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'
C=R/'READERPLUS_INDEPENDENT_1024_TEST_1000.json'; CBASE=R/'READERPLUS_TEST_1000.json'; COST=R/'READERPLUS_TEST_1000_COST.json'; DS=R/'DEEPSEEK_FLASH_41_TEST_1000.json'; NV=R/'NATIVE_4B_TEST_1000.json'; OUT=R/'READERPLUS_INDEPENDENT_1024_THREE_MODEL_ANALYSIS.json'
def pair(a,b):
 onlya=onlyb=both=neither=0
 for k in a:
  x=bool(a[k]); y=bool(b[k])
  if x and y: both+=1
  elif x: onlya+=1
  elif y: onlyb+=1
  else: neither+=1
 n=onlya+onlyb; p=sum(math.comb(n,k) for k in range(n+1) if math.comb(n,k)<=math.comb(n,onlya))/(2**n) if n else 1.0
 return {'only_a':onlya,'only_b':onlyb,'both':both,'neither':neither,'mcnemar_exact_p':p}
def main():
 c=json.loads(C.read_text(encoding='utf-8')); base=json.loads(CBASE.read_text(encoding='utf-8')); cost=json.loads(COST.read_text(encoding='utf-8')); ds=json.loads(DS.read_text(encoding='utf-8')); nv=json.loads(NV.read_text(encoding='utf-8'))
 cm={r['id']:bool(r['variant_correct']) for r in c['records']}; bm={r['id']:bool(r['correct']) for r in base['records']}; ds4={r['id']:bool(r['vote_correct']) for r in ds['records']}; dss={r['id']:bool(r['single_order_correct']) for r in ds['records']}; nvm={r['id']:bool(r['correct']) for r in nv['records']}
 ids=set(cm); assert ids==set(bm)==set(ds4)==set(nvm) and len(ids)==1000
 sub=defaultdict(lambda:{'count':0,'readerplus':0,'deepseek4':0,'native':0})
 for r in base['records']:
  s=r['subject']; x=sub[s]; x['count']+=1; x['readerplus']+=int(cm[r['id']]); x['deepseek4']+=int(ds4[r['id']]); x['native']+=int(nvm[r['id']])
 reader_features=cost['reader']['input_tokens']; native_input=c['native_input_tokens']; native_output=c['native_generated_tokens']; rp_input=reader_features+native_input; rp_output=native_output; rp_total=rp_input+rp_output
 out={'title':'ReaderPlus Independent-1024 vs 4B Native vs DeepSeek-Flash 4.1','comparison_protocol':'ReaderPlus four-order Reader + independent Native slow path; DeepSeek four-order vote; 4B Native four-order vote','count':1000,'readerplus':{'correct':c['variant_correct'],'accuracy':c['variant_accuracy'],'fast_correct':c['by_route']['fast']['variant_correct'],'fast_count':c['by_route']['fast']['count'],'slow_correct':c['by_route']['slow']['variant_correct'],'slow_count':c['by_route']['slow']['count'],'slow_accuracy':c['by_route']['slow']['variant_accuracy'],'parse_failures':c['slow_parse_failures'],'fallback_called':c['fallback_called'],'fallback_applied':c['fallback_applied'],'reader_feature_input_tokens':reader_features,'native_input_tokens':native_input,'native_generated_tokens':native_output,'total_tokens':rp_total,'seconds':c['seconds'],'pilot_records_reused':c['preloaded_pilot_records']},'native_4b':{'correct':nv['correct'],'accuracy':nv['accuracy'],'input_tokens':nv['input_tokens'],'generated_tokens':nv['generated_tokens'],'total_tokens':nv['input_tokens']+nv['generated_tokens'],'seconds':nv['seconds']},'deepseek_flash_41_four_order':{'correct':ds['four_order_vote']['correct'],'accuracy':ds['four_order_vote']['accuracy'],'input_tokens':ds['usage']['prompt_tokens'],'generated_tokens':ds['usage']['completion_tokens'],'total_tokens':ds['usage']['total_tokens'],'seconds':ds['timing']['wall_seconds'],'workers':8,'unanimous':ds['four_order_vote']['unanimous'],'single_order_correct':ds['single_order']['correct'],'single_order_accuracy':ds['single_order']['accuracy']},'baseline_readerplus':{'correct':base['correct'],'accuracy':base['accuracy'],'seconds':base['seconds']},'pairwise':{'readerplus_vs_native':pair(cm,nvm),'readerplus_vs_deepseek_four_order':pair(cm,ds4),'deepseek_four_order_vs_native':pair(ds4,nvm),'readerplus_vs_baseline':pair(cm,bm)},'subject':dict(sorted(sub.items())),'token_per_correct':{'readerplus':rp_total/c['variant_correct'],'native':(nv['input_tokens']+nv['generated_tokens'])/nv['correct'],'deepseek_four_order':ds['usage']['total_tokens']/ds['four_order_vote']['correct']},'time_note':'ReaderPlus seconds is the measured Independent-1024 slow-path generation/fallback phase, with Reader routing/features reused from the baseline. Native seconds is its recorded four-order run. DeepSeek seconds is four-order API wall time with 8 workers. These are not single-request latency measurements.','caveat':'ReaderPlus reuses 50 slow pilot records; prompt and 1024-token budget were selected after that pilot. Treat the 1,000-question candidate as test-informed, not an independent held-out confirmation.'}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(out,ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
