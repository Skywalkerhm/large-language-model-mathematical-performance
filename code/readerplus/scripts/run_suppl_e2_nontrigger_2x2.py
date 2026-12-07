# -*- coding: utf-8 -*-
"""E2: run the draft x candidate 2x2 on 200 subject-stratified non-trigger problems
(problems whose first answer was already parseable) with the local Qwen3.5-4B."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))
OUT = ROOT / "study_supplementary" / "e2"
CONDITIONS = [("DRAFT_OPT_32", "draft", True), ("DRAFT_NOOPT_32", "draft", False),
              ("EMPTY_OPT_32", "empty", True), ("EMPTY_NOOPT_32", "empty", False)]
SEED = 2026110303
N_SAMPLE = 200


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def allocate(counts, total):
    pop = sum(counts.values())
    raw = {k: v * total / pop for k, v in counts.items()}
    alloc = {k: math.floor(v) for k, v in raw.items()}
    for k in sorted(raw, key=lambda k: (raw[k] - alloc[k], k), reverse=True)[: total - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    import torch
    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer

    sealed = {r["id"]: r for r in rj(ROOT / "data" / "paired_math_v2" / "HOLDOUT800_SEALED.jsonl")}
    rq3 = {r["id"]: r for r in rj(ROOT / "reports" / "READERPLUS_HOLDOUT800_RQ3.jsonl")}
    trigger = {r["question_id"] for r in rj(ROOT / "study_recovery_confirm_v1" / "development" / "questions.jsonl")}
    nontrigger = [qid for qid in rq3 if qid not in trigger]
    counts = Counter(sealed[q]["subject"] for q in nontrigger)
    alloc = allocate(dict(counts), N_SAMPLE)
    sampled = []
    for subject in sorted(counts):
        pool = sorted([q for q in nontrigger if sealed[q]["subject"] == subject],
                      key=lambda q: hashlib.sha256(f"{SEED}|{q}".encode()).hexdigest())
        sampled.extend(pool[: alloc[subject]])
    sampled = sorted(sampled)

    base = ROOT / "study_recovery_confirm_v1"
    system = (base / "prompts" / "system.txt").read_text(encoding="utf-8")
    template = (base / "prompts" / "completion.txt").read_text(encoding="utf-8")
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw" / "e2_runs.jsonl"
    done = {(r["question_id"], r["condition"]) for r in rj(raw)} if raw.exists() else set()
    jobs = []
    for qid in sampled:
        for cid, mat, opt in CONDITIONS:
            if (qid, cid) in done:
                continue
            draft = rq3[qid]["A"]["text"]
            material = draft if mat == "draft" else ""
            options = "\n".join(f"{i+1}. {c}" for i, c in enumerate(sealed[qid]["candidates"])) if opt else ""
            user = (template.replace("{question_text}", sealed[qid]["question"])
                    .replace("{material_text}", material).replace("{options_text}", options))
            jobs.append((qid, cid, user))
    if args.limit:
        jobs = jobs[:args.limit]
    load_s = NATIVE.load()
    print(json.dumps({"sample": len(sampled), "pending": len(jobs), "already": len(done),
                      "model": NATIVE.model_label, "load_s": round(load_s, 2)}, ensure_ascii=False), flush=True)
    started = time.perf_counter()
    with raw.open("a", encoding="utf-8") as sink:
        for i, (qid, cid, user) in enumerate(jobs, 1):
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
            sc = score_final_answer(text, sealed[qid]["boxed_answer"])
            rec = {"study": "suppl_e2", "question_id": qid, "subject": sealed[qid]["subject"],
                   "condition": cid, "content": text, "correct": sc["correct"],
                   "submission_valid": sc["submission_valid"], "parseable": sc["prediction"] is not None,
                   "prediction": sc["prediction"].latex if sc["prediction"] is not None else None,
                   "output_tokens": int(out_ids.shape[-1]),
                   "stop_reason": "length" if out_ids.shape[-1] >= 32 else "eos"}
            sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
            sink.flush()
            if i % 80 == 0 or i == len(jobs):
                print(json.dumps({"progress": i, "total": len(jobs),
                                  "elapsed_s": round(time.perf_counter() - started, 1),
                                  "correct": sum(bool(r["correct"]) for r in rj(raw))}, ensure_ascii=False), flush=True)
    print(json.dumps({"done": len(rj(raw)), "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
