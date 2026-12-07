
from __future__ import annotations
import json
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'
Q=R.parents[1]/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'
OLD=R/'READERPLUS_TEST_358_FINAL.json'; OLD_COST=R/'READERPLUS_COST_BREAKDOWN.json'; OUT=R/'READERPLUS_TEST_1000.jsonl'
def main():
 rows=[json.loads(x) for x in Q.read_text(encoding='utf-8').splitlines() if x.strip()]
 old=json.loads(OLD.read_text(encoding='utf-8')); oldcost={r['id']:r for r in json.loads(OLD_COST.read_text(encoding='utf-8'))['records']}
 current=[json.loads(x) for x in OUT.read_text(encoding='utf-8').splitlines() if x.strip()] if OUT.exists() else []
 cur={r['id']:r for r in current}; out=[]; reused=0; kept=0
 for row in rows:
  rid=row['id']
  if rid in cur:
   out.append(cur[rid]); kept+=1; continue
  if rid not in {r['id'] for r in old['records']}: continue
  rec=next(r for r in old['records'] if r['id']==rid).copy()
  c=oldcost.get(rid,{})
  rec['native_input_tokens']=c.get('native_main_input_tokens',rec.get('native_input_tokens',0))
  rec['seconds']=10.46
  rec['seconds_estimated']=True
  rec['native_input_tokens_partial']=True
  rec['reused_from_358']=True
  out.append(rec); reused+=1
 # Write old-complete prefix plus currently finished new records in source order.
 OUT.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in out),encoding='utf-8')
 print(json.dumps({'rows_written':len(out),'current_kept':kept,'frozen_reused':reused,'remaining':1000-len(out)},indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
