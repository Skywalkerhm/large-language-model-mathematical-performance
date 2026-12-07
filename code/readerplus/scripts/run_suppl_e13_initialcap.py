# -*- coding: utf-8 -*-
"""E13: initial-draft cap robustness (512 / 2048) on 198 problems."""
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
OUT = ROOT / "study_supplementary" / "e13"


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def generate(native, system, user, max_new):
    import torch
    with native.lock:
        batch = native.tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
        enc = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
        gen = native.model.generate(input_ids=enc, max_new_tokens=max_new, do_sample=False,
                                    num_beams=1, repetition_penalty=1.0,
                                    pad_token_id=native.tokenizer.eos_token_id)
        torch.cuda.synchronize()
        out = gen[0, enc.shape[-1]:]
        return native.tokenizer.decode(out, skip_special_tokens=True).strip(), int(out.shape[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--caps", default="512")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--stage", choices=("draft", "recover", "all"), default="all")
    args = ap.parse_args()
    caps = [int(c) for c in args.caps.split(",") if c.strip()]
    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer
    base = ROOT / "study_recovery_confirm_v1"
    questions = {r["question_id"]: r for r in rj(base / "development" / "questions.jsonl")}
    cands = {r["question_id"]: r for r in rj(base / "development" / "candidates.jsonl")}
    primary = sorted(q for q, r in questions.items() if r["draft_class"] == "intermediate_only_truncated")
    system = (base / "prompts" / "system.txt").read_text(encoding="utf-8")
    initial = (base / "prompts" / "initial.txt").read_text(encoding="utf-8")
    completion = (base / "prompts" / "completion.txt").read_text(encoding="utf-8")
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    drafts_path = OUT / "raw" / "e13_drafts.jsonl"
    recover_path = OUT / "raw" / "e13_recover.jsonl"
    done_drafts = {(r["question_id"], r["cap"]) for r in rj(drafts_path)} if drafts_path.exists() else set()
    load_s = NATIVE.load()
    print(json.dumps({"caps": caps, "stage": args.stage, "model": NATIVE.model_label,
                      "load_s": round(load_s, 2)}, ensure_ascii=False), flush=True)
    started = time.perf_counter()
    if args.stage in ("draft", "all"):
        jobs = [(q, cap) for cap in caps for q in primary if (q, cap) not in done_drafts]
        if args.limit:
            jobs = jobs[:args.limit]
        with drafts_path.open("a", encoding="utf-8") as sink:
            for i, (qid, cap) in enumerate(jobs, 1):
                user = initial.replace("{question_text}", questions[qid]["question_text"])
                text, ntok = generate(NATIVE, system, user, cap)
                sink.write(json.dumps({"study": "suppl_e13", "question_id": qid, "cap": cap,
                                       "content": text, "output_tokens": ntok}, ensure_ascii=False) + "\n")
                sink.flush()
                if i % 50 == 0 or i == len(jobs):
                    print(json.dumps({"stage": "draft", "progress": i, "total": len(jobs),
                                      "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)
    if args.stage in ("recover", "all"):
        drafts = {}
        for r in rj(drafts_path):
            drafts[(r["question_id"], r["cap"])] = r["content"]
        done_rec = {(r["question_id"], r["cap"], r["condition"]) for r in rj(recover_path)} if recover_path.exists() else set()
        jobs = []
        for cap in caps:
            for qid in primary:
                if (qid, cap) not in drafts:
                    continue
                for cid, material in (("DRAFT_OPT_32", drafts[(qid, cap)]), ("EMPTY_OPT_32", "")):
                    if (qid, cap, cid) in done_rec:
                        continue
                    options = "\n".join(f"{j+1}. {c}" for j, c in enumerate(cands[qid]["candidates"]))
                    user = (completion.replace("{question_text}", questions[qid]["question_text"])
                            .replace("{material_text}", material).replace("{options_text}", options))
                    jobs.append((qid, cap, cid, user))
        if args.limit:
            jobs = jobs[:args.limit]
        with recover_path.open("a", encoding="utf-8") as sink:
            for i, (qid, cap, cid, user) in enumerate(jobs, 1):
                text, ntok = generate(NATIVE, system, user, 32)
                sc = score_final_answer(text, questions[qid]["reference_answer"])
                sink.write(json.dumps({"study": "suppl_e13", "question_id": qid, "cap": cap,
                                       "condition": cid, "content": text, "correct": sc["correct"],
                                       "submission_valid": sc["submission_valid"],
                                       "parseable": sc["prediction"] is not None,
                                       "prediction": sc["prediction"].latex if sc["prediction"] is not None else None,
                                       "output_tokens": ntok}, ensure_ascii=False) + "\n")
                sink.flush()
                if i % 50 == 0 or i == len(jobs):
                    print(json.dumps({"stage": "recover", "progress": i, "total": len(jobs),
                                      "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)
    print(json.dumps({"done": True, "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
