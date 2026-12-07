# -*- coding: utf-8 -*-
"""E5: re-shuffle candidate order on 100 problems and re-run the two option conditions."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))
OUT = ROOT / "study_supplementary" / "e5"
SEED = 2026110801
N = 100


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    import torch
    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer

    base = ROOT / "study_recovery_confirm_v1"
    questions = {r["question_id"]: r for r in rj(base / "development" / "questions.jsonl")}
    cands = {r["question_id"]: r for r in rj(base / "development" / "candidates.jsonl")}
    drafts = {r["question_id"]: r["raw_generated_text"] for r in rj(base / "development" / "initial_runs.jsonl")}
    primary = sorted(q for q, r in questions.items() if r["draft_class"] == "intermediate_only_truncated")
    by_subject = {}
    for q in primary:
        by_subject.setdefault(questions[q]["subject"], []).append(q)
    sampled = []
    share = max(1, N // len(by_subject))
    for subject in sorted(by_subject):
        pool = sorted(by_subject[subject], key=lambda q: hashlib.sha256(f"{SEED}|{q}".encode()).hexdigest())
        sampled.extend(pool[:share])
    sampled = sorted(sampled)[:N]
    system = (base / "prompts" / "system.txt").read_text(encoding="utf-8")
    template = (base / "prompts" / "completion.txt").read_text(encoding="utf-8")
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw" / "e5_runs.jsonl"
    done = {(r["question_id"], r["condition"]) for r in rj(raw)} if raw.exists() else set()
    rng = random.Random(SEED)
    jobs = []
    order_info = {}
    for qid in sampled:
        values = list(cands[qid]["candidates"])
        rng.shuffle(values)
        new_gold = values.index(cands[qid]["candidates"][cands[qid]["correct_position"]]) if False else None
        gold_value = cands[qid]["candidates"][cands[qid]["correct_position"]]
        new_gold = values.index(gold_value)
        order_info[qid] = {"old": int(cands[qid]["correct_position"]) + 1, "new": int(new_gold) + 1, "candidates": values}
        for cid, mat in (("DRAFT_OPT_32", "draft"), ("EMPTY_OPT_32", "empty")):
            if (qid, cid) in done:
                continue
            material = drafts[qid] if mat == "draft" else ""
            options = "\n".join(f"{i+1}. {c}" for i, c in enumerate(values))
            user = (template.replace("{question_text}", questions[qid]["question_text"])
                    .replace("{material_text}", material).replace("{options_text}", options))
            jobs.append((qid, cid, new_gold + 1, user))
    if args.limit:
        jobs = jobs[:args.limit]
    load_s = NATIVE.load()
    print(json.dumps({"sample": len(sampled), "pending": len(jobs), "already": len(done),
                      "model": NATIVE.model_label, "load_s": round(load_s, 2)}, ensure_ascii=False), flush=True)
    started = time.perf_counter()
    with raw.open("a", encoding="utf-8") as sink:
        for i, (qid, cid, new_pos, user) in enumerate(jobs, 1):
            with NATIVE.lock:
                batch = NATIVE.tokenizer.apply_chat_template(
                    [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
                enc = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
                gen = NATIVE.model.generate(input_ids=enc, max_new_tokens=32, do_sample=False,
                                            num_beams=1, repetition_penalty=1.0,
                                            pad_token_id=NATIVE.tokenizer.eos_token_id)
                torch.cuda.synchronize()
                out_ids = gen[0, enc.shape[-1]:]
                text = NATIVE.tokenizer.decode(out_ids, skip_special_tokens=True).strip()
            sc = score_final_answer(text, questions[qid]["reference_answer"])
            rec = {"study": "suppl_e5", "question_id": qid, "subject": questions[qid]["subject"],
                   "condition": cid, "new_gold_position": new_pos, "content": text,
                   "correct": sc["correct"], "submission_valid": sc["submission_valid"],
                   "parseable": sc["prediction"] is not None,
                   "prediction": sc["prediction"].latex if sc["prediction"] is not None else None}
            sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
            sink.flush()
            if i % 50 == 0 or i == len(jobs):
                print(json.dumps({"progress": i, "total": len(jobs),
                                  "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)
    (OUT / "order_map.json").write_text(json.dumps(order_info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"done": len(rj(raw)), "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
