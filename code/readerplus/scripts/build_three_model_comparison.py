
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'reports'
RP=R/'READERPLUS_TEST_358_FINAL.json'
DS=R/'DEEPSEEK_FLASH_41_TEST_358_FINAL.json'
NATIVE=ROOT.parent/'semstate_math_lab/reports/evaluation/MATH500_4B_READER_VS_NATIVE_4ORDER.json'
OUT=R/'THREE_MODEL_TEST_358_SUMMARY.json'

def mcnemar(a:dict,b:dict):
    only_a=only_b=both=neither=0
    for key in a:
        aa=bool(a[key]); bb=bool(b[key])
        if aa and bb: both+=1
        elif aa: only_a+=1
        elif bb: only_b+=1
        else: neither+=1
    n=only_a+only_b
    p=sum(math.comb(n,k) for k in range(n+1) if math.comb(n,k)<=math.comb(n,only_a))/(2**n) if n else 1.0
    return {'only_a':only_a,'only_b':only_b,'both':both,'neither':neither,'mcnemar_exact_p':p}

def main():
    rp=json.loads(RP.read_text(encoding='utf-8'))
    ds=json.loads(DS.read_text(encoding='utf-8'))
    nv=json.loads(NATIVE.read_text(encoding='utf-8'))
    rp_map={r['id']:bool(r['correct']) for r in rp['records']}
    ds_map={r['id']:bool(r['correct']) for r in ds['records']}
    native_map={r['id']:bool(r['native_correct']) for r in nv['records']}
    ds_rec={r['id']:r for r in ds['records']}
    native_rec={r['id']:r for r in nv['records']}
    subjects=defaultdict(lambda:{'count':0,'readerplus':0,'native':0,'deepseek':0})
    for rec in rp['records']:
        s=rec['subject']; subjects[s]['count']+=1; subjects[s]['readerplus']+=int(rp_map[rec['id']]); subjects[s]['native']+=int(native_map[rec['id']]); subjects[s]['deepseek']+=int(ds_map[rec['id']])
    ds_usage=ds['usage']; ds_single=ds['single_order']; ds_vote=ds['four_order_vote']
    out={
      'task':'ReaderPlus vs 4B Native vs DeepSeek-V4.1-Flash, same 358 MATH-500 numeric four-choice, four cyclic orders, no tools',
      'count':rp['count'],
      'models':{
        'readerplus':{'correct':rp['final_correct'],'accuracy':rp['final_accuracy'],'fast_correct':rp['fast_correct'],'fast_count':rp['fast_count'],'fast_accuracy':rp['fast_accuracy'],'slow_correct':rp['slow_correct'],'slow_count':rp['slow_count'],'slow_accuracy':rp['slow_accuracy'],'seconds':None,'input_tokens':None,'output_tokens':None,'total_tokens':None},
        'native_4b':{'correct':nv['native']['correct'],'accuracy':nv['native']['accuracy'],'seconds':nv['native']['seconds'],'input_tokens':nv['native']['input_tokens'],'output_tokens':nv['native']['generated_tokens'],'total_tokens':nv['native']['input_tokens']+nv['native']['generated_tokens']},
        'deepseek_flash_41':{'model_id':'deepseek-flash','model_name':'DeepSeek-V4.1-Flash-1017','single_order_correct':ds_single['correct'],'single_order_accuracy':ds_single['accuracy'],'four_order_correct':ds_vote['correct'],'four_order_accuracy':ds_vote['accuracy'],'seconds':ds['timing']['wall_seconds'],'workers':8,'input_tokens':ds_usage['prompt_tokens'],'output_tokens':ds_usage['completion_tokens'],'total_tokens':ds_usage['total_tokens'],'calls':ds['timing']['calls'],'mean_latency_seconds':ds['timing']['mean_latency_seconds'],'unanimous':ds_vote['unanimous'],'per_order_correct':ds['per_order_correct']}
      },
      'pairwise':{
        'readerplus_vs_native':mcnemar(rp_map,native_map),
        'deepseek_vs_native':mcnemar(ds_map,native_map),
        'readerplus_vs_deepseek':mcnemar(rp_map,ds_map)
      },
      'subject':dict(sorted(subjects.items())),
      'oracle_union':{'readerplus_or_deepseek_correct':sum(int(rp_map[k] or ds_map[k]) for k in rp_map),'accuracy':sum(int(rp_map[k] or ds_map[k]) for k in rp_map)/len(rp_map)},
      'deepseek':{'requested_model':ds['requested_model'],'actual_model':ds['actual_model'],'single_order_accuracy':ds_single['accuracy'],'four_order_accuracy':ds_vote['accuracy'],'unanimous':ds_vote['unanimous'],'per_order_correct':ds['per_order_correct'],'note':ds.get('source')},
      'note':'DeepSeek headline uses four-order voting to match the other groups. Single-order accuracy is reported separately. DeepSeek timing used 8 concurrent API workers and is not a local single-device latency measurement.'
    }
    # attach precise RP cost from cost breakdown
    cb=json.loads((R/'READERPLUS_COST_BREAKDOWN.json').read_text(encoding='utf-8'))
    out['models']['readerplus'].update({'seconds':cb['combined']['seconds'],'input_tokens':cb['combined']['input_tokens'],'output_tokens':cb['combined']['generated_tokens'],'total_tokens':cb['combined']['total_tokens']})
    OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(out,ensure_ascii=False,indent=2)[:14000])
    print('wrote',OUT)
if __name__=='__main__': main()
