
from __future__ import annotations
import json,math
from collections import defaultdict
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'
CAND=R/'READERPLUS_INDEPENDENT_1024_TEST_1000.json'; BASE=R/'READERPLUS_TEST_1000.json'; DS=R/'DEEPSEEK_FLASH_41_TEST_1000.json'; NV=R/'NATIVE_4B_TEST_1000.json'; OUT=R/'READERPLUS_INDEPENDENT_1024_SUMMARY.json'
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
 c=json.loads(CAND.read_text(encoding='utf-8')); b=json.loads(BASE.read_text(encoding='utf-8')); ds=json.loads(DS.read_text(encoding='utf-8')); nv=json.loads(NV.read_text(encoding='utf-8'))
 cmap={r['id']:bool(r['variant_correct']) for r in c['records']}; bmap={r['id']:bool(r['correct']) for r in b['records']}; dsm={r['id']:bool(r['single_order_correct']) for r in ds['records']}; nvm={r['id']:bool(r['correct']) for r in nv['records']}
 assert set(cmap)==set(bmap)==set(dsm)==set(nvm) and len(cmap)==1000
 sub=defaultdict(lambda:{'count':0,'baseline':0,'candidate':0,'deepseek_single':0,'native':0})
 for r in b['records']:
  s=r['subject']; x=sub[s]; x['count']+=1; x['baseline']+=int(bmap[r['id']]); x['candidate']+=int(cmap[r['id']]); x['deepseek_single']+=int(dsm[r['id']]); x['native']+=int(nvm[r['id']])
 out={'name':'ReaderPlus Independent-1024 candidate','count':1000,'candidate':{'correct':c['variant_correct'],'accuracy':c['variant_accuracy'],'fast_correct':c['by_route']['fast']['variant_correct'],'fast_count':c['by_route']['fast']['count'],'slow_correct':c['by_route']['slow']['variant_correct'],'slow_count':c['by_route']['slow']['count'],'slow_accuracy':c['by_route']['slow']['variant_accuracy'],'parse_failures':c['slow_parse_failures'],'fallback_called':c['fallback_called'],'fallback_applied':c['fallback_applied'],'changed_records':c['changed_records'],'changed_correct':c['changed_correct'],'changed_wrong':c['changed_wrong'],'native_generated_tokens':c['native_generated_tokens'],'native_input_tokens':c['native_input_tokens'],'seconds':c['seconds'],'preloaded_pilot_records':c['preloaded_pilot_records']},'baseline':{'correct':b['correct'],'accuracy':b['accuracy'],'fast_correct':b['fast_correct'],'fast_count':b['fast_count'],'slow_correct':b['slow_correct'],'slow_count':b['slow_count'],'slow_accuracy':b['slow_accuracy']},'comparisons':{'candidate_vs_baseline':pair(cmap,bmap),'candidate_vs_deepseek_single':pair(cmap,dsm),'candidate_vs_native':pair(cmap,nvm)},'deepseek_single':{'correct':ds['single_order']['correct'],'accuracy':ds['single_order']['accuracy']},'native':{'correct':nv['correct'],'accuracy':nv['accuracy']},'subject':dict(sorted(sub.items())),'caveat':'The 100-question pilot records were reused; prompt and 1024-token budget were selected after seeing that pilot. This is a test-informed candidate, not an independent held-out confirmation.'}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps(out,ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
