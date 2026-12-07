# -*- coding: utf-8 -*-
"""Expand the retention study to the full 198-problem primary cohort.

Builds OFULL / O600(leading) / OTAIL(trailing) / EMPTY materials for all 198
primary problems and runs any condition not already present. Reuses the existing
60-problem runs from mechanism_audit_v2 + study_retention_tail_v1 via the shared
materials schema, but writes all new runs under study_retention_full_v1.
"""
import argparse, csv, hashlib, json, random, sys, time, traceback
from pathlib import Path

import torch

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))

CONFIRM = ROOT / "study_recovery_confirm_v1" / "development"
AUDIT = ROOT / "mechanism_audit_v2"
STUDY = ROOT / "study_retention_full_v1"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
MAX_TOKENS = 600
CONDITIONS = [("OFULL_OPT_32","ofull"),("O600_OPT_32","o600"),("OTAIL_OPT_32","otail"),("EMPTY_OPT_32","empty")]
SEED = 2026110303

def rj(p):
    if not p.exists(): return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

def th(t): return hashlib.sha256(t.encode("utf-8")).hexdigest()

def truncate_head(text, tok, max_tokens):
    ids = tok.encode(text, add_special_tokens=False)
    if len(ids) <= max_tokens: return text
    clipped = tok.decode(ids[:max_tokens], skip_special_tokens=True)
    floor = int(max_tokens*0.75); cands=[]
    for m in ("\n\n","\n",". "):
        pos = clipped.rfind(m)
        if pos >= 0:
            pre = clipped[:pos].strip()
            if len(tok.encode(pre, add_special_tokens=False)) >= floor: cands.append(pre)
    return max(cands, key=len) if cands else clipped.strip()

def truncate_tail(text, tok, max_tokens):
    ids = tok.encode(text, add_special_tokens=False)
    if len(ids) <= max_tokens: return text
    clipped = tok.decode(ids[-max_tokens:], skip_special_tokens=True)
    floor = int(max_tokens*0.75); cands=[]
    for m in ("\n\n","\n",". "):
        pos = clipped.find(m)
        if pos >= 0:
            post = clipped[pos+len(m):].strip()
            if len(tok.encode(post, add_special_tokens=False)) >= floor: cands.append(post)
    return max(cands, key=len) if cands else clipped.strip()

def generate_once(native, system, user, max_new_tokens):
    started = time.perf_counter()
    with native.lock:
        native.last_activity = time.monotonic()
        batch = native.tokenizer.apply_chat_template(
            [{"role":"system","content":system},{"role":"user","content":user}],
            tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
        enc = (batch["input_ids"] if hasattr(batch,"keys") else batch).to("cuda")
        gen = native.model.generate(input_ids=enc, max_new_tokens=max_new_tokens,
            do_sample=False, num_beams=1, repetition_penalty=1.0,
            pad_token_id=native.tokenizer.eos_token_id)
        torch.cuda.synchronize()
        out = gen[0, enc.shape[-1]:]
        text = native.tokenizer.decode(out, skip_special_tokens=True).strip()
        native.last_activity = time.monotonic()
    return {"raw_output": text, "input_tokens": int(enc.shape[-1]),
            "output_tokens": int(out.shape[-1]),
            "stop_reason": "length" if out.shape[-1] >= max_new_tokens else "eos",
            "seconds": round(time.perf_counter()-started,4), "thinking_enabled": False}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer

    for d in (STUDY, STUDY/"materials", STUDY/"raw", STUDY/"tables"):
        d.mkdir(parents=True, exist_ok=True)

    questions = {r["question_id"]:r for r in rj(CONFIRM/"questions.jsonl")}
    candidates = {r["question_id"]:r for r in rj(CONFIRM/"candidates.jsonl")}
    drafts = {r["question_id"]:r["raw_generated_text"] for r in rj(CONFIRM/"initial_runs.jsonl")}
    primary = [q for q,r in questions.items() if r["draft_class"]=="intermediate_only_truncated"]

    load_s = NATIVE.load()
    tok = NATIVE.tokenizer
    materials = []
    for qid in sorted(primary):
        full = drafts[qid]
        materials.append({
            "question_id": qid, "subject": questions[qid]["subject"],
            "question_text": questions[qid]["question_text"],
            "reference_answer": questions[qid]["reference_answer"],
            "candidates": candidates[qid]["candidates"],
            "correct_position": candidates[qid]["correct_position"],
            "ofull": full,
            "o600": truncate_head(full, tok, MAX_TOKENS),
            "otail": truncate_tail(full, tok, MAX_TOKENS),
            "empty": "",
            "ofull_tokens": len(tok.encode(full, add_special_tokens=False)),
            "o600_tokens": len(tok.encode(truncate_head(full,tok,MAX_TOKENS), add_special_tokens=False)),
            "otail_tokens": len(tok.encode(truncate_tail(full,tok,MAX_TOKENS), add_special_tokens=False)),
        })
    (STUDY/"materials"/"retention_materials.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in materials), encoding="utf-8")
    byq = {r["question_id"]:r for r in materials}

    # schedule: every primary question x 4 conditions, shuffled per question
    rng = random.Random(SEED)
    schedule=[]
    for qid in sorted(primary):
        conds = CONDITIONS[:]; rng.shuffle(conds)
        for order,(cid,key) in enumerate(conds):
            schedule.append({"question_id":qid,"condition_id":cid,"material_key":key,
                             "max_new_tokens":32,"run_order":order})
    with (STUDY/"materials"/"schedule.csv").open("w",newline="",encoding="utf-8") as h:
        w=csv.DictWriter(h, fieldnames=list(schedule[0].keys())); w.writeheader(); w.writerows(schedule)

    # seed with existing 60-problem runs (OFULL/O600/EMPTY from P2, OTAIL from tail control)
    out_path = STUDY/"raw"/"completion_runs.jsonl"
    done = {(r["question_id"], r["condition"]) for r in rj(out_path)}
    p2 = {}
    for r in rj(AUDIT/"raw"/"p2_completion_runs.jsonl"):
        p2.setdefault(r["question_id"],{})[r["condition"]] = r
    tail60 = {r["question_id"]:r for r in rj(ROOT/"study_retention_tail_v1"/"raw"/"tail_completion_runs.jsonl")}
    # seed existing 60 into the full study file if not present
    if not out_path.exists():
        with out_path.open("w", encoding="utf-8") as sink:
            for qid in sorted(p2):
                for cid in ("OFULL_OPT_32","O600_OPT_32","EMPTY_OPT_32"):
                    r = p2[qid].get(cid)
                    if not r: continue
                    rec = {"study_version":"study_retention_full_v1","phase":"P2_FULL","question_id":qid,
                           "subject":r["subject"],"condition":cid,"material_key":r["material_key"],
                           "raw_output":r["raw_output"],"input_tokens":r["input_tokens"],
                           "output_tokens":r["output_tokens"],"stop_reason":r["stop_reason"],
                           "seconds":r["seconds"],"thinking_enabled":r["thinking_enabled"],
                           "format_valid":r["format_valid"],"parseable":r["parseable"],
                           "normalized_answer":r.get("normalized_answer"),"correct":bool(r["correct"]),
                           "scorer_version":r.get("scorer_version","recovery_v2_scoring_20261103"),
                           "seeded_from":"mechanism_audit_v2"}
                    sink.write(json.dumps(rec, ensure_ascii=False)+"\n")
                t = tail60.get(qid)
                if t:
                    rec = {"study_version":"study_retention_full_v1","phase":"P2_FULL","question_id":qid,
                           "subject":t["subject"],"condition":"OTAIL_OPT_32","material_key":"otail",
                           "raw_output":t["raw_output"],"input_tokens":t["input_tokens"],
                           "output_tokens":t["output_tokens"],"stop_reason":t["stop_reason"],
                           "seconds":t["seconds"],"thinking_enabled":t["thinking_enabled"],
                           "format_valid":t["format_valid"],"parseable":t["parseable"],
                           "normalized_answer":t.get("normalized_answer"),"correct":bool(t["correct"]),
                           "scorer_version":t.get("scorer_version","recovery_v2_scoring_20261103"),
                           "seeded_from":"study_retention_tail_v1"}
                    sink.write(json.dumps(rec, ensure_ascii=False)+"\n")

    done = {(r["question_id"], r["condition"]) for r in rj(out_path)}
    system = (AUDIT/"prompts"/"system.txt").read_text(encoding="utf-8")
    template = (AUDIT/"prompts"/"completion.txt").read_text(encoding="utf-8")
    pending = [s for s in schedule if (s["question_id"], s["condition_id"]) not in done]
    if args.limit: pending = pending[:args.limit]
    print(json.dumps({"status":"started","pending":len(pending),"already":len(done),
                      "model":NATIVE.model_label,"load_s":round(load_s,3)}, ensure_ascii=False), flush=True)

    started = time.perf_counter()
    with out_path.open("a", encoding="utf-8") as sink:
        for i,s in enumerate(pending,1):
            m = byq[s["question_id"]]
            options = "\n".join(f"{j+1}. {c}" for j,c in enumerate(m["candidates"]))
            user = (template.replace("{question_text}", m["question_text"])
                    .replace("{material_text}", m[s["material_key"]])
                    .replace("{options_text}", options))
            try:
                res = generate_once(NATIVE, system, user, 32)
            except Exception:
                traceback.print_exc(); raise
            sc = score_final_answer(res["raw_output"], m["reference_answer"])
            rec = {"study_version":"study_retention_full_v1","phase":"P2_FULL",
                   "question_id":s["question_id"],"subject":m["subject"],"condition":s["condition_id"],
                   "material_key":s["material_key"],"prompt":user,"prompt_hash":th(user),
                   "material_hash":th(m[s["material_key"]]),"option_hash":th(options),
                   "run_order":s["run_order"],"timestamp":time.time(),**res,
                   "format_valid":sc["submission_valid"],"parseable":sc["prediction"] is not None,
                   "normalized_answer":sc["prediction"].latex if sc["prediction"] is not None else None,
                   "correct":sc["correct"],"scorer_version":"recovery_v2_scoring_20261103",
                   "seeded_from":"new_run"}
            sink.write(json.dumps(rec, ensure_ascii=False)+"\n"); sink.flush()
            if i % 40 == 0 or i == len(pending):
                rows = rj(out_path)
                print(json.dumps({"progress":i,"total":len(pending),
                    "elapsed_s":round(time.perf_counter()-started,1),
                    "records":len(rows),"correct":sum(bool(r["correct"]) for r in rows)}, ensure_ascii=False), flush=True)
    print(json.dumps({"status":"done","completed":len(rj(out_path)),
        "elapsed_s":round(time.perf_counter()-started,1),"output":str(out_path)}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
