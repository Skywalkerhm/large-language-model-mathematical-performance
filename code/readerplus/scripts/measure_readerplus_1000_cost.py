
from __future__ import annotations
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from readerplus.config import ORDERS
from readerplus.generator import NativeGenerator
from src.answer_ranking_features import build_prompt
Q=ROOT.parent/'semstate_math_lab/data/normalized/math_test_strict_1000_numeric.jsonl'
RP=ROOT/'reports/READERPLUS_TEST_1000.json'; OUT=ROOT/'reports/READERPLUS_TEST_1000_COST.json'
def count_fallback(tok,question,cands,solution):
 lines='\n'.join(f'{i+1}. ${c}$' for i,c in enumerate(cands))
 prompt=(f'Problem: {question}\nOptions:\n{lines}\nA partial solution is below. Based on it, return only the option number (1-4) that is best supported. Do not explain.\nPartial solution:\n{solution}')
 batch=tok.apply_chat_template([{'role':'system','content':'You are a careful mathematical judge. Return only the option number.'},{'role':'user','content':prompt}],tokenize=True,add_generation_prompt=True,return_tensors='pt',enable_thinking=False)
 return int(batch['input_ids'].shape[1])

def count_reader(tok,question,cands,analysis=None):
 context=question if not analysis else f'{question}\nDecision basis:\n{analysis}'; total=0
 for order in ORDERS:
  body,_=build_prompt(context,[cands[i] for i in order],include_question=True)
  prompt=tok.apply_chat_template([{'role':'user','content':body}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
  total+=int(tok(prompt,truncation=False,return_tensors='pt')['input_ids'].shape[1])
 return total
def main():
 rows={json.loads(x)['id']:json.loads(x) for x in Q.read_text(encoding='utf-8').splitlines() if x.strip()}
 rp=json.loads(RP.read_text(encoding='utf-8')); gen=NativeGenerator(); tok=gen.native.tokenizer; first=second=0; per=[]
 for r in rp['records']:
  row=rows[r['id']]; f=count_reader(tok,row['question'],row['candidates']); s=0
  if r['route']=='slow': s=count_reader(tok,row['question'],row['candidates'],r['analysis'])
  native_input=r['native_input_tokens']
  if r.get('native_input_tokens_partial') and r.get('native_final_index') is None:
   native_input+=count_fallback(tok,row['question'],row['candidates'],r['solution'])
  first+=f; second+=s; per.append({'id':r['id'],'route':r['route'],'reader_first_input_tokens':f,'reader_second_input_tokens':s,'native_input_tokens':native_input,'native_generated_tokens':r['native_generated_tokens']})
 native_in=sum(x['native_input_tokens'] for x in per); native_out=sum(r['native_generated_tokens'] for r in rp['records']); total_in=first+second+native_in
 out={'count':rp['count'],'fast_count':rp['fast_count'],'slow_count':rp['slow_count'],'reader':{'first_pass_input_tokens':first,'second_pass_input_tokens':second,'input_tokens':first+second,'generated_tokens':0},'native':{'input_tokens':native_in,'generated_tokens':native_out},'combined':{'input_tokens':total_in,'generated_tokens':native_out,'total_tokens':total_in+native_out,'seconds':rp['seconds']},'records':per,'note':'Reader token counts are exact tokenizer counts for four cyclic orders; Native counts are recorded during generation and include fallback calls.'}
 OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print(json.dumps({k:out[k] for k in ('reader','native','combined')},ensure_ascii=False,indent=2)); print('wrote',OUT)
if __name__=='__main__':main()
