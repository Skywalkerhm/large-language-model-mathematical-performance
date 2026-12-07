"""Offline reanalysis of archived calls; never loads a model or calls an API."""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def rows(p):
    return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def equivalent(a,b):
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(equivalent(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):
        return len(a)==len(b) and all(equivalent(x,y) for x,y in zip(a,b))
    if isinstance(a,float) and isinstance(b,float):
        return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-15)
    return a==b

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,default=ROOT/'reproduced')
    args=ap.parse_args(); out=args.output.resolve()
    if out.exists(): raise SystemExit('Use a new output directory; existing outputs are never overwritten.')
    if out==ROOT or ROOT in out.parents and out.relative_to(ROOT).parts[0] in {'data','results','code','paper','docs'}:
        raise SystemExit('Output must be outside archived source directories.')
    out.mkdir(parents=True); work=out/'workspace'; rp=work/'readerplus'
    # Restore the historical directory layout in a disposable copy. Raw files in
    # data/ and results/ are never modified. Analysis code alone is executed.
    shutil.copytree(ROOT/'results/readerplus',rp)
    shutil.copytree(ROOT/'data/readerplus',rp/'data')
    shutil.copytree(ROOT/'code/readerplus/scripts',rp/'scripts')
    shutil.copytree(ROOT/'code/readerplus/src',rp/'src')
    shutil.copytree(ROOT/'code/semstate_math_lab',work/'semstate_math_lab')
    for p in (rp/'scripts').glob('*.py'):
        s=p.read_text(encoding='utf-8-sig')
        s=re.sub(r'^ROOT = Path\(r"C:.*?"\).*$', 'ROOT = Path(__file__).resolve().parents[1]',s,flags=re.M)
        p.write_text(s,encoding='utf-8')
    sys.path[:0]=[str(rp/'scripts'),str(rp/'src'),str(work/'semstate_math_lab')]
    from recovery_v2_scoring import score_final_answer
    gold={}
    for p in (ROOT/'data/readerplus/paired_math_v2').glob('*.jsonl'):
        for r in rows(p):
            if 'id' in r and 'boxed_answer' in r: gold[r['id']]=r['boxed_answer']
    for study in ['study_recovery_core_v1','study_recovery_core_v2','study_recovery_confirm_v1']:
        for r in rows(rp/study/'development/questions.jsonl'):gold[r['question_id']]=r['reference_answer']
    files=[rp/'study_recovery_core_v2/development/completion_runs.jsonl',rp/'study_recovery_confirm_v1/development/primary_runs.jsonl',rp/'study_recovery_confirm_v1/development/sensitivity_runs.jsonl',rp/'study_retention_full_v1/raw/completion_runs.jsonl']
    files+=sorted((rp/'study_supplementary').glob('*/raw/*runs.jsonl'))
    differences=[]; summary={}; rescored=out/'rescored';rescored.mkdir()
    for p in files:
        key=str(p.relative_to(rp)); recs=rows(p); normalized=[]
        for r in recs:
            text=r.get('raw_generated_text',r.get('raw_output',r.get('content')))
            sc=score_final_answer(text,gold[r['question_id']]); valid=sc['prediction'] is not None
            old_valid=r.get('parseable',r.get('valid_final'))
            record={'question_id':r['question_id'],'condition':r.get('condition_id',r.get('condition')),'scorer_version':'recovery_v2_restored_20261207','correct':bool(sc['correct']),'parseable':valid,'submission_valid':sc['submission_valid'],'archived_correct':r['correct'],'archived_parseable':old_valid}
            normalized.append(record)
            if bool(r['correct'])!=record['correct'] or old_valid is not None and bool(old_valid)!=valid:
                differences.append({'source':key,'raw_output':text,**record})
        dest=rescored/key;dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in normalized))
        summary[key]={'records':len(recs),'correct':sum(r['correct'] for r in normalized),'parseable':sum(r['parseable'] for r in normalized),'format_valid':sum(r['submission_valid'] for r in normalized)}
        print('Rescored',key,len(recs),flush=True)
    (out/'scoring_differences.json').write_text(json.dumps(differences,indent=2,ensure_ascii=False))
    (out/'scoring_summary.json').write_text(json.dumps(summary,indent=2))
    expected={("paired_math_v2/algebra/23.json",c) for c in ["DRAFT_NOOPT_32","DRAFT_NOOPT_512"]}
    assert len(differences)==2 and {(d['question_id'],d['condition']) for d in differences}==expected
    assert all(d['source'].startswith('study_recovery_core_v2/') and d['correct'] and d['parseable'] for d in differences)
    dev=rows(rescored/'study_recovery_core_v2/development/completion_runs.jsonl')
    short=[r for r in dev if r['condition'].endswith('_32')]
    assert len(short)==390 and sum(r['parseable'] for r in short)==389
    # Run archived statistics using the original algorithms, seed and ordering.
    analyses=['analyze_recovery_study_v2.py','analyze_recovery_confirmation.py','analyze_retention_full_198.py','analyze_suppl_e1.py','analyze_suppl_e3_localize.py','analyze_suppl_e5_position.py','analyze_suppl_e8_noninferior.py','analyze_suppl_e10_overlap.py','analyze_suppl_e11_scoring.py']
    env={**os.environ,'PYTHONPATH':os.pathsep.join(sys.path[:3])}
    for name in analyses:
        log=out/(name+'.log')
        with log.open('w') as f: subprocess.run([sys.executable,str(rp/'scripts'/name)],env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
        print('Analyzed',name,flush=True)
    for e,target in [('e2','e2_results.json'),('e4','e4_256_results.json'),('e12','e12_results.json')]:
        cmd=[sys.executable,str(rp/'scripts/analyze_suppl_2x2_generic.py'),'--raw',str(rp/f'study_supplementary/{e}/raw/{e}_runs.jsonl'),'--out',str(rp/f'study_supplementary/{e}/{target}')]
        with (out/f'{e}_analysis.log').open('w') as f: subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
    for e,a,b,target in [('e6','TAIL_ORIGINAL','TAIL_PARAPHRASE','e6_orig_vs_para.json'),('e6','TAIL_ORIGINAL','TAIL_MUTATED','e6_orig_vs_mut.json'),('e7','DRAFT_NOOPT_32','EMPTY_NOOPT_32','e7_results.json')]:
        cmd=[sys.executable,str(rp/'scripts/analyze_suppl_pairwise.py'),'--raw',str(rp/f'study_supplementary/{e}/raw/{e}_runs.jsonl'),'--a',a,'--b',b,'--out',str(rp/f'study_supplementary/{e}/{target}')]
        with (out/f'{target}.log').open('w') as f: subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
    # Counts and reported precision must agree; tolerate platform float roundoff only.
    checks={}
    for rel in ['study_recovery_core_v2/development/tables/results.json','study_recovery_confirm_v1/development/tables/results.json','study_retention_full_v1/tables/retention_198_results.json']:
        checks[rel]=equivalent(json.loads((rp/rel).read_text()),json.loads((ROOT/'results/readerplus'/rel).read_text()))
    for e,name in [('e1','e1_results'),('e2','e2_results'),('e3','e3_localization'),('e4','e4_256_results'),('e5','e5_results'),('e6','e6_orig_vs_para'),('e6','e6_orig_vs_mut'),('e7','e7_results'),('e8','e8_noninferior'),('e10','e10_overlap'),('e11','e11_scoring'),('e12','e12_results')]:
        rel=f'study_supplementary/{e}/{name}.json'
        checks[rel]=equivalent(json.loads((rp/rel).read_text()),json.loads((ROOT/'results/readerplus'/rel).read_text()))
    checks['archived_sources_unchanged']=all(digest(p)==h for p,h in original_hashes.items())
    (out/'verification.json').write_text(json.dumps(checks,indent=2))
    if not all(checks.values()): raise SystemExit('Verification differences: inspect verification.json; no experiment was run.')
    print('PASS: tables match within floating-point roundoff and archived files are unchanged.',flush=True)

if __name__=='__main__':
    original_hashes={p:digest(p) for base in ['data','results'] for p in (ROOT/base).rglob('*') if p.is_file()}
    main()
