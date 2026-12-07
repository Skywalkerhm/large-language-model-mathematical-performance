# -*- coding: utf-8 -*-
import json, csv, random, sys, io
from collections import Counter, defaultdict
from pathlib import Path
from scipy.stats import binomtest, chi2_contingency

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
CONFIRM = ROOT / "study_recovery_confirm_v1" / "development"
MECH = ROOT / "mechanism_audit_v2"
CORE2 = ROOT / "study_recovery_core_v2" / "development"
MECH1 = ROOT / "study_recovery_mechanism_v1" / "development"
OUT = ROOT / "reports" / "paper_strengthening"
OUT.mkdir(parents=True, exist_ok=True)

BOOTSTRAP_SEED = 2026103104
A,B,C,D = "DRAFT_OPT_32","DRAFT_NOOPT_32","EMPTY_OPT_32","EMPTY_NOOPT_32"

def read_jsonl(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

def safe_rate(v): return round(v*100,2)

def bootstrap_ci(values, reps=10000):
    rng=random.Random(BOOTSTRAP_SEED); n=len(values); means=[]
    for _ in range(reps):
        s=[values[rng.randrange(n)] for _ in range(n)]; means.append(sum(s)/n)
    means.sort(); return [means[249], means[9749]]

def holm(pvs):
    ordered=sorted(pvs.items(), key=lambda kv: kv[1]); adj={}; prev=0.0
    for i,(k,p) in enumerate(ordered):
        v=min(1.0,(len(ordered)-i)*p); prev=max(prev,v); adj[k]=prev
    return adj

def binary_test(x,y,name):
    n10=sum(a==1 and b==0 for a,b in zip(x,y)); n01=sum(a==0 and b==1 for a,b in zip(x,y))
    p=float(binomtest(n10,n10+n01,0.5).pvalue) if n10+n01 else 1.0
    dif=[a-b for a,b in zip(x,y)]; ci=bootstrap_ci(dif)
    return {"comparison":name,"n":len(x),"n10":n10,"n01":n01,
            "diff_pp":safe_rate(sum(dif)/len(dif)),"ci95_pp":[safe_rate(ci[0]),safe_rate(ci[1])],"p":p}

# ---- load data ----
questions = {r["question_id"]: r for r in read_jsonl(CONFIRM/"questions.jsonl")}
cands = {r["question_id"]: r for r in read_jsonl(CONFIRM/"candidates.jsonl")}
primary = read_jsonl(CONFIRM/"primary_runs.jsonl")
sensitivity = read_jsonl(CONFIRM/"sensitivity_runs.jsonl")

def correctness_by_q(runs):
    m=defaultdict(dict)
    for r in runs:
        m[r["question_id"]][r["condition_id"]] = int(bool(r["correct"]))
    return m

prim = correctness_by_q(primary)
sens = correctness_by_q(sensitivity)

def build(rows_by_q, qids):
    out={c:[] for c in (A,B,C,D)}
    for q in qids:
        row=rows_by_q[q]
        for c in (A,B,C,D): out[c].append(row.get(c,0))
    return out

p198 = build(prim, [q for q,r in questions.items() if r["draft_class"]=="intermediate_only_truncated"])
all201 = {}
for c in (A,B,C,D):
    all201[c] = p198[c] + [ sens[q].get(c,0) for q,r in questions.items() if r["draft_class"]=="explicit_conclusion_unparsed" ]

results = {}
# 198 primary
t_draft198 = binary_test(p198[A], p198[C], "A-C draft gain (198)")
t_opt198   = binary_test(p198[A], p198[B], "A-B option gain (198)")
t_draft201 = binary_test(all201[A], all201[C], "A-C draft gain (201 sensitivity)")
t_opt201   = binary_test(all201[A], all201[B], "A-B option gain (201 sensitivity)")
for t in (t_draft198,t_opt198,t_draft201,t_opt201): results[t["comparison"]]=t
# holm over the two 201 sensitivity tests (pre-registered family)
hp = holm({"draft201": t_draft201["p"], "opt201": t_opt201["p"]})
t_draft201["holm_p"]=hp["draft201"]; t_opt201["holm_p"]=hp["opt201"]
results["draft201_holm_p"]=hp["draft201"]; results["opt201_holm_p"]=hp["opt201"]

# condition accuracy tables
def acc_table(rows_by_q, qids):
    return {c: (sum(rows_by_q[c]), len(rows_by_q[c])) for c in (A,B,C,D)}
results["acc_198"]={c:{"correct":v[0],"n":v[1],"acc":safe_rate(v[0]/v[1])} for c,v in acc_table(p198,[]).items() if v[1]}
results["acc_201"]={c:{"correct":sum(all201[c]),"n":len(all201[c]),"acc":safe_rate(sum(all201[c])/len(all201[c]))} for c in (A,B,C,D)}

# ---- position audit ----
positions={}
for q,r in cands.items():
    if q in questions:
        cp = r["correct_position"]  # 0-indexed
        positions[q] = int(cp)+1
# distribution over 198 primary + 3 sensitivity
pos_dist = Counter()
for q in questions:
    if q in positions: pos_dist[positions[q]] += 1
results["position_distribution_201"]=dict(sorted(pos_dist.items()))

def per_position_accuracy(runs, qids):
    # runs: list of dict with question_id, condition_id, correct
    # only conditions with options (A, C)
    tab = defaultdict(lambda: [0,0])  # pos -> [correct, total]
    for r in runs:
        if r["condition_id"] not in (A,C): continue
        if r["question_id"] not in positions: continue
        pos = positions[r["question_id"]]
        tab[pos][1]+=1; tab[pos][0]+= int(bool(r["correct"]))
    return {p:{"correct":v[0],"n":v[1],"acc":safe_rate(v[0]/v[1]) if v[1] else None} for p,v in sorted(tab.items())}

results["per_position_accuracy_A"] = per_position_accuracy(primary, positions)
results["per_position_accuracy_C"] = per_position_accuracy(primary, positions)
# combine A+C for a position effect test
comb = {}
for r in primary:
    if r["condition_id"] in (A,C) and r["question_id"] in positions:
        pos=positions[r["question_id"]]
        comb.setdefault(pos,[0,0]); comb[pos][1]+=1; comb[pos][0]+=int(bool(r["correct"]))
# chi-square of correctness by position (rows=position 1..4, cols=correct/incorrect)
mat = [[comb[p][0], comb[p][1]-comb[p][0]] for p in sorted(comb) if comb[p][1]>0]
if len(mat)>=2 and all(sum(row) for row in mat):
    chi2, pchi, dof, _ = chi2_contingency(mat)
    results["position_chi2_A_C"]={"chi2":chi2,"p":pchi,"dof":dof,"table":{p:comb[p] for p in sorted(comb)}}
else:
    results["position_chi2_A_C"]={"error":"insufficient"}

# ---- call accounting ----
def nlines(p): 
    return sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0
results["call_accounting"]={
  "development_core_v2": {
     "initial_drafts_65": nlines(CORE2/"initial_runs.jsonl"),
     "completion_10_conditions_650": nlines(CORE2/"completion_runs.jsonl"),
     "diagnostic_65": nlines(CORE2/"diagnostic_runs.jsonl"),
  },
  "confirm": {
     "smoke_40": nlines(CONFIRM.parent/"checks"/"smoke_runs.jsonl"),
     "primary_792": nlines(CONFIRM/"primary_runs.jsonl"),
     "sensitivity_12": nlines(CONFIRM/"sensitivity_runs.jsonl"),
     "reused_initial_drafts_201": nlines(CONFIRM/"initial_runs.jsonl"),
  },
  "retention_p2": {
     "smoke_30": nlines(MECH/"raw"/"p2_smoke_runs.jsonl"),
     "full_180": nlines(MECH/"raw"/"p2_completion_runs.jsonl"),
  },
  "mechanism_variant_generation_deepseek_api_185": nlines(MECH1/"variant_api_calls.jsonl"),
}

(OUT/"strengthening_analysis.json").write_text(json.dumps(results, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps(results, ensure_ascii=False, indent=2))

