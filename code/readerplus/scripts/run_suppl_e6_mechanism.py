# -*- coding: utf-8 -*-
"""E6: tail-excerpt mechanism control. Build paraphrase/mutation variants of the
tail excerpt with DeepSeek, then test tail-original / paraphrase / mutation on the local 4B."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))
OUT = ROOT / "study_supplementary" / "e6"
KEYFILE = ROOT.parent / "key.rtf"
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def key():
    return re.search(r"sk-[A-Za-z0-9]{32}", KEYFILE.read_text(encoding="utf-8", errors="replace")).group(0)


def call(system, user, json_mode=False):
    payload = {"model": MODEL, "messages": [{"role": "system", "content": system},
               {"role": "user", "content": user}], "temperature": 0, "max_tokens": 1200, "stream": False}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {key()}", "Content-Type": "application/json"}
    for attempt in range(4):
        try:
            r = requests.post(URL, headers=headers, json=payload, timeout=180)
            if r.status_code == 429 or 500 <= r.status_code < 600:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            return (r.json()["choices"][0].get("message") or {}).get("content") or ""
        except Exception:
            time.sleep(2 ** attempt)
    return ""


def build_variants():
    (OUT / "variants").mkdir(parents=True, exist_ok=True)
    path = OUT / "variants" / "tail_variants.jsonl"
    mech_ids = {r["question_id"] for r in rj(ROOT / "study_recovery_mechanism_v1" / "development" / "variants.jsonl")}
    existing = [r for r in rj(path) if r["question_id"] in mech_ids] if path.exists() else []
    existing = list({r["question_id"]: r for r in existing}.values())
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in existing), encoding="utf-8")
    done = {r["question_id"] for r in existing}
    mats = {r["question_id"]: r for r in rj(ROOT / "study_retention_full_v1" / "materials" / "retention_materials.jsonl")}
    questions = {r["question_id"]: r for r in rj(ROOT / "study_recovery_confirm_v1" / "development" / "questions.jsonl")}
    mats = {q: mats[q] for q in mech_ids if q in mats}
    variants = []
    for qid in sorted(mats):
        if qid in done:
            continue
        tail = mats[qid]["otail"]
        question = questions[qid]["question_text"]
        para = call("You rewrite a mathematical draft in different natural language while preserving every "
                    "mathematical expression, number, variable, equation, condition and inference exactly. Keep "
                    "the step order. Do not add, remove or solve anything. Do not add a final answer. Return only "
                    "the rewritten draft.", f"QUESTION:\n{question}\n\nDRAFT:\n{tail}")
        mut = call("You construct controlled mathematical counterfactuals. Identify exactly one key mathematical "
                   "relation in the DRAFT that can be changed locally by changing an operator, sign, coefficient, "
                   "exponent, or equality direction. The change must alter the mathematical meaning. Do not solve "
                   "the problem. Return strict JSON with keys before, after, why_changes_math. The before string "
                   "must be an exact unique substring copied from DRAFT.", f"QUESTION:\n{question}\n\nDRAFT:\n{tail}",
                   json_mode=True)
        mutated = tail
        try:
            parsed = json.loads(mut)
            before, after = str(parsed.get("before") or ""), str(parsed.get("after") or "")
            if before and tail.count(before) == 1:
                mutated = tail.replace(before, after, 1)
        except Exception:
            pass
        rec = {"question_id": qid, "subject": mats[qid]["subject"], "tail": tail,
               "paraphrase": para.strip(), "mutated": mutated,
               "paraphrase_valid": bool(para.strip()), "mutation_changed": mutated != tail}
        with path.open("a", encoding="utf-8") as sink:
            sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
        variants.append(rec)
        print(json.dumps({"built": len(variants), "qid": qid,
                          "para": rec["paraphrase_valid"], "mut": rec["mutation_changed"]}, ensure_ascii=False), flush=True)


def run_conditions(limit=0):
    import torch
    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer
    variants = {r["question_id"]: r for r in rj(OUT / "variants" / "tail_variants.jsonl")}
    mats = {r["question_id"]: r for r in rj(ROOT / "study_retention_full_v1" / "materials" / "retention_materials.jsonl")}
    questions = {r["question_id"]: r for r in rj(ROOT / "study_recovery_confirm_v1" / "development" / "questions.jsonl")}
    base = ROOT / "study_recovery_confirm_v1"
    system = (base / "prompts" / "system.txt").read_text(encoding="utf-8")
    template = (base / "prompts" / "completion.txt").read_text(encoding="utf-8")
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw" / "e6_runs.jsonl"
    done = {(r["question_id"], r["condition"]) for r in rj(raw)} if raw.exists() else set()
    jobs = []
    for qid, v in variants.items():
        for cond, material in (("TAIL_ORIGINAL", v["tail"]), ("TAIL_PARAPHRASE", v["paraphrase"]),
                               ("TAIL_MUTATED", v["mutated"])):
            if (qid, cond) in done:
                continue
            options = "\n".join(f"{i+1}. {c}" for i, c in enumerate(mats[qid]["candidates"]))
            user = (template.replace("{question_text}", questions[qid]["question_text"])
                    .replace("{material_text}", material).replace("{options_text}", options))
            jobs.append((qid, cond, user))
    if limit:
        jobs = jobs[:limit]
    NATIVE.load()
    started = time.perf_counter()
    with raw.open("a", encoding="utf-8") as sink:
        for i, (qid, cond, user) in enumerate(jobs, 1):
            with NATIVE.lock:
                batch = NATIVE.tokenizer.apply_chat_template(
                    [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
                enc = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
                gen = NATIVE.model.generate(input_ids=enc, max_new_tokens=32, do_sample=False,
                                            num_beams=1, repetition_penalty=1.0,
                                            pad_token_id=NATIVE.tokenizer.eos_token_id)
                torch.cuda.synchronize()
                out = gen[0, enc.shape[-1]:]
                text = NATIVE.tokenizer.decode(out, skip_special_tokens=True).strip()
            sc = score_final_answer(text, questions[qid]["reference_answer"])
            sink.write(json.dumps({"study": "suppl_e6", "question_id": qid, "condition": cond,
                                   "content": text, "correct": sc["correct"],
                                   "submission_valid": sc["submission_valid"],
                                   "parseable": sc["prediction"] is not None,
                                   "prediction": sc["prediction"].latex if sc["prediction"] is not None else None},
                                  ensure_ascii=False) + "\n")
            sink.flush()
            if i % 40 == 0 or i == len(jobs):
                print(json.dumps({"progress": i, "total": len(jobs),
                                  "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("variants", "run", "all"), default="all")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    if args.stage in ("variants", "all"):
        build_variants()
    if args.stage in ("run", "all"):
        run_conditions(args.limit)


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
