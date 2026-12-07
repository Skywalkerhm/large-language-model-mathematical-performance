
from __future__ import annotations
import hashlib,json,re,unicodedata
from collections import Counter,defaultdict
from pathlib import Path
import duckdb
WORKSPACE=Path(__file__).resolve().parents[3]
SEM=WORKSPACE/'math/semstate_math_lab'
R=WORKSPACE/'math/readerplus/reports'
TRAIN=SEM/'data/normalized/math_answer_reader_v1.jsonl'
TEST=SEM/'data/normalized/math_test_strict_1000_numeric.jsonl'
OLD=SEM/'data/normalized/math500_five_head_numeric.jsonl'
MATH500=SEM/'data/raw/math500/test.jsonl'
RAW=SEM/'data/raw/hendrycks_math_test'
OUT=R/'MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.json'

def qkey(s): return re.sub(r'\s+','',unicodedata.normalize('NFKC',s)).casefold()
def tokens(s):
 s=unicodedata.normalize('NFKC',s).lower(); s=re.sub(r'\\[a-zA-Z]+',' ',s); s=re.sub(r'[^a-z0-9]+',' ',s)
 return set(re.sub(r'\s+',' ',s).strip().split())
def jac(a,b): return len(a&b)/len(a|b) if a and b else 0.0
def digest(p): return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()

def main():
 train=[json.loads(x) for x in TRAIN.read_text(encoding='utf-8').splitlines() if x]
 test=[json.loads(x) for x in TEST.read_text(encoding='utf-8').splitlines() if x]
 old=[json.loads(x) for x in OLD.read_text(encoding='utf-8').splitlines() if x]
 math500=[json.loads(x) for x in MATH500.read_text(encoding='utf-8').splitlines() if x]
 assert len(test)==1000
 train_ids={r['id'] for r in train}; train_q={qkey(r['question']) for r in train}; math500_q={qkey(r['problem']) for r in math500}
 test_ids={r['id'] for r in test}; test_q={qkey(r['question']) for r in test}
 train_tokens=[tokens(r['question']) for r in train]
 max_scores=[]; nearest=[]
 for r in test:
  qt=tokens(r['question']); best=0.0; bid=None
  for tr,tt in zip(train,train_tokens):
   s=jac(qt,tt)
   if s>best: best=s; bid=tr['id']
  max_scores.append(best); nearest.append((round(best,6),r['id'],bid))
 old_by_id={r['id']:r for r in old}; test_by_id={r['id']:r for r in test}
 reused=[i for i in test_ids if i in old_by_id]
 extras=[r for r in test if r['id'] not in old_by_id]
 assert len(reused)>0 and len(reused)+len(extras)==1000
 assert all(test_by_id[i]['question']==old_by_id[i]['question'] and test_by_id[i]['candidates']==old_by_id[i]['candidates'] and test_by_id[i]['gold_index']==old_by_id[i]['gold_index'] for i in reused)
 # verify extra source rows exist and match
 con=duckdb.connect(); raw_by_subject={}
 for p in RAW.rglob('*.parquet'):
  raw_by_subject[p.parent.name]=con.execute(f"select problem from read_parquet('{p.as_posix()}')").fetchall()
 extra_match=0
 for r in extras:
  cat=r['subject']; idx=r['source_index']; extra_match+=int(raw_by_subject[cat][idx][0]==r['question'])
 candidates_ok=True
 for r in test:
  if len(r['candidates'])!=4 or len(set(r['candidate_canonical']))!=4 or not (0<=r['gold_index']<4): candidates_ok=False
 audit={'date':'2026-10-21','count':len(test),'integrity':{'unique_ids':len(test_ids),'unique_questions':len(test_q),'id_overlap_with_train':len(test_ids&train_ids),'exact_question_overlap_with_train':len(test_q&train_q),'question_overlap_with_math500_source':len(test_q&math500_q),'candidate_structures_valid':candidates_ok,'reused_old_358_count':len(reused),'new_questions_count':len(extras),'new_source_rows_verified':extra_match,'output_sha256':digest(TEST)},'near_duplicate':{'threshold':0.80,'max_jaccard':max(max_scores),'ge_080_count':sum(x>=0.80 for x in max_scores),'mean_best_jaccard':sum(max_scores)/len(max_scores),'top10':sorted(nearest,reverse=True)[:10]},'subject_counts':dict(Counter(r['subject'] for r in test)),'gold_position_counts':dict(Counter(r['gold_index'] for r in test)),'verdict':{'exact_train_leak':False,'near_duplicate_ge_080':sum(x>=0.80 for x in max_scores),'pass':len(test)==1000 and not (test_ids&train_ids) and not (test_q&train_q) and sum(x>=0.80 for x in max_scores)==0 and candidates_ok and extra_match==len(extras)}}
 OUT.write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(audit,ensure_ascii=False,indent=2)[:12000])
 print('wrote',OUT)
if __name__=='__main__': main()
