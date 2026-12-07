# -*- coding: utf-8 -*-
"""E4: budget robustness of the draft x candidate 2x2 (local 4B, 198 problems)."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))
OUT = ROOT / "study_supplementary" / "e4"
CONDITIONS = [("DRAFT_OPT_32", "draft", True), ("DRAFT_NOOPT_32", "draft", False),
              ("EMPTY_OPT_32", "empty", True), ("EMPTY_NOOPT_32", "empty", False)]


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budgets", default="256")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    budgets = [int(b) for b in args.budgets.split(",") if b.strip()]
    import torch
    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer

    base = ROOT / "study_recovery_confirm_v1"
    questions = {r["question_id"]: r for r in rj(base / "development" / "questions.jsonl")}
    candidates = {r["question_id"]: r for r in rj(base / "development" / "candidates.jsonl")}
    drafts = {r["question_id"]: r["raw_generated_text"] for r in rj(base / "development" / "initial_runs.jsonl")}
    primary = sorted(q for q, r in questions.items() if r["draft_class"] == "intermediate_only_truncated")
    system = (base / "prompts" / "system.txt").read_text(encoding="utf-8")
    template = (base / "prompts" / "completion.txt").read_text(encoding="utf-8")
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw" / "e4_runs.jsonl"
    done = {(r["question_id"], r["condition"], r["budget"]) for r in rj(raw)} if raw.exists() else set()
    jobs = []
    for budget in budgets:
        for qid in primary:
            for cid, mat, opt in CONDITIONS:
                if (qid, cid, budget) in done:
                    continue
                material = drafts[qid] if mat == "draft" else ""
                options = "\n".join(f"{i+1}. {c}" for i, c in enumerate(candidates[qid]["candidates"])) if opt else ""
                user = (template.replace("{question_text}", questions[qid]["question_text"])
                        .replace("{material_text}", material).replace("{options_text}", options))
                jobs.append((qid, cid, budget, user))
    if args.limit:
        jobs = jobs[:args.limit]
    load_s = NATIVE.load()
    print(json.dumps({"pending": len(jobs), "budgets": budgets, "already": len(done),
                      "model": NATIVE.model_label, "load_s": round(load_s, 2)}, ensure_ascii=False), flush=True)
    started = time.perf_counter()
    with raw.open("a", encoding="utf-8") as sink:
        for i, (qid, cid, budget, user) in enumerate(jobs, 1):
            with NATIVE.lock:
                batch = NATIVE.tokenizer.apply_chat_template(
                    [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
                enc = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
                gen = NATIVE.model.generate(input_ids=enc, max_new_tokens=budget, do_sample=False,
                                            num_beams=1, repetition_penalty=1.0,
                                            pad_token_id=NATIVE.tokenizer.eos_token_id)
                torch.cuda.synchronize()
                out_ids = gen[0, enc.shape[-1]:]
                text = NATIVE.tokenizer.decode(out_ids, skip_special_tokens=True).strip()
            sc = score_final_answer(text, questions[qid]["reference_answer"])
            rec = {"study": "suppl_e4", "question_id": qid, "subject": questions[qid]["subject"],
                   "condition": cid, "budget": budget, "content": text, "correct": sc["correct"],
                   "submission_valid": sc["submission_valid"], "parseable": sc["prediction"] is not None,
                   "prediction": sc["prediction"].latex if sc["prediction"] is not None else None,
                   "output_tokens": int(out_ids.shape[-1]),
                   "stop_reason": "length" if out_ids.shape[-1] >= budget else "eos"}
            sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
            sink.flush()
            if i % 100 == 0 or i == len(jobs):
                print(json.dumps({"progress": i, "total": len(jobs),
                                  "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)
    print(json.dumps({"done": len(rj(raw)), "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
