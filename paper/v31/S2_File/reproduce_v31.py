"""Rebuild v31 Tables 1–3 from the archived binary outcomes. Python 3.11+, SciPy."""
import csv,json,random,sys
from pathlib import Path
from collections import Counter
from statistics import mean
from scipy.stats import binomtest,ttest_1samp
base=Path(__file__).resolve().parent
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()/'v31_output'
out.mkdir(exist_ok=False,parents=True)
def save(p,rows,root=out):
    with (root/p).open('w',newline='',encoding='utf8') as f:
        csv.writer(f,lineterminator='\n').writerows(rows)
def read(p):
    with p.open() as f: return [json.loads(l) for l in f if l.strip()]
fields=['question_id','both','draft','candidates','question','full','beginning','end','empty']
def extract(repo):
    src=repo/'results/readerplus'
    main=read(src/'study_recovery_confirm_v1/development/primary_runs.jsonl')
    ret=read(src/'study_retention_full_v1/raw/completion_runs.jsonl')
    def pivot(rows,key,order):
        d={}
        for r in rows:
            index=(r['question_id'],r[key])
            assert index not in d and r['correct'] in [0,1]
            d[index]=int(r['correct'])
        assert len(d)==792
        return {q:[d[q,c+'_OPT_32' if c in ('OFULL','O600','OTAIL','EMPTY') else c+'_32'] for c in order] for q in sorted({i[0] for i in d})}
    x=pivot(main,'condition_id',['DRAFT_OPT','DRAFT_NOOPT','EMPTY_OPT','EMPTY_NOOPT'])
    y=pivot(ret,'condition',['OFULL','O600','OTAIL','EMPTY'])
    assert x.keys()==y.keys() and len(x)==198
    return [[k]+x[k]+y[k] for k in x]
if len(sys.argv)>2:
    rows=extract(Path(sys.argv[2]))
    save('paired.csv',[fields]+rows)
    if (base/'paired.csv').exists():
        assert (out/'paired.csv').read_text()==(base/'paired.csv').read_text()
else:
    with (base/'paired.csv').open() as f:
        r=csv.reader(f)
        assert next(r)==fields
        rows=[[q]+list(map(int,v)) for q,*v in r]
assert len(set(r[0] for r in rows))==len(rows)==198
a,b,c,d,f,h,t,e=list(zip(*[r[1:] for r in rows]))
assert list(map(sum,(a,b,c,d,f,h,t,e)))==[118,67,92,18,118,96,116,92]
def ci(x):
    rng=random.Random(2026103104)
    means=sorted(sum(x[rng.randrange(198)] for _ in x)*100/198 for _ in range(10000))
    return [round(means[k],2) for k in [249,9749]]
def diff(x,y): return [i-j for i,j in zip(x,y)]
def compare(name,pairs,k):
    records=[]
    for i,(label,x,y) in enumerate(pairs):
        v=diff(x,y)
        g,l=v.count(1),v.count(-1)
        p=binomtest(g,g+l).pvalue if i<k else None
        records.append([label,sum(y),sum(x),g,l,round(100*mean(v),2),*(ci(v) if i<k else [None,None]),p,None])
    adj=0
    for j,r in enumerate(sorted(records[:k],key=lambda r:r[-2])):
        adj=max(adj,min(1,r[-2]*(k-j)))
        r[-1]=adj
    save(name,[['change','before','after','gains','losses','net_pp','lo_pp','hi_pp','p_exact','p_Holm']]+records)
compare('table1.csv',[('draft_with_candidates',a,c),('candidates_with_draft',a,b),('draft_alone',b,d),('candidates_alone',c,d)],2)
counts=Counter(zip(diff(b,d),diff(a,c)))
lab={1:'gain',0:'same',-1:'loss'}
tab=[[counts[i,j] for j in lab] for i in lab]
assert tab==[[26,28,2],[13,114,8],[0,4,3]]
assert list(map(sum,tab))==[56,135,7] and list(map(sum,zip(*tab)))==[39,146,13]
assert sum(map(sum,tab))==198
save('table2.csv',[['without_by_with',*lab.values(),'total']]+[[key,*row,sum(row)] for key,row in zip(lab.values(),tab)]+[['total',*map(sum,zip(*tab)),198]])
v=diff(diff(a,c),diff(b,d))
stat=ttest_1samp(v,0)
save('interaction.csv',[['net_pp','lo_pp','hi_pp','t','df','p_two_sided'],[round(mean(v)*100,2),*ci(v),stat.statistic,197,stat.pvalue]])
compare('table3.csv',[('beginning_to_end',t,h),('empty_to_beginning',h,e),('empty_to_end',t,e),('beginning_to_full',f,h),('end_to_full',f,t),('empty_to_full',f,e)],6)
