# -*- coding: utf-8 -*-
"""Build trailing-excerpt materials and run the 60-question tail control condition.

Symmetric to the leading-excerpt (O600) condition: keep the last ~600 tokens of the
full draft, trimmed to start at a paragraph/sentence boundary, with the same >=0.75*600
floor as the leading excerpt. Same prompt, same 32-token greedy protocol.
"""
import argparse, csv, hashlib, json, sys, time, traceback
import torch
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))

STUDY = ROOT / "study_retention_tail_v1"
AUDIT = ROOT / "mechanism_audit_v2"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
MAX_TOKENS = 600

def read_jsonl(p):
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

def text_hash(t): return hashlib.sha256(t.encode("utf-8")).hexdigest()

def truncate_to_tail(text, tokenizer, max_tokens):
    ids = tokenizer.encode(text, add_special_tokens=False)
    if len(ids) <= max_tokens:
        return text
    clipped = tokenizer.decode(ids[-max_tokens:], skip_special_tokens=True)
    floor = int(max_tokens * 0.75)
    candidates = []
    for marker in ("\n\n", "\n", ". "):
        pos = clipped.find(marker)
        if pos >= 0:
            tail = clipped[pos + len(marker):].strip()
            if len(tokenizer.encode(tail, add_special_tokens=False)) >= floor:
                candidates.append(tail)
    return max(candidates, key=len) if candidates else clipped.strip()

def generate_once(native, system, user, max_new_tokens):
    started = time.perf_counter()
    with native.lock:
        native.last_activity = time.monotonic()
        batch = native.tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=True, add_generation_prompt=True, return_tensors="pt", enable_thinking=False)
        encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
        generated = native.model.generate(input_ids=encoded, max_new_tokens=max_new_tokens,
            do_sample=False, num_beams=1, repetition_penalty=1.0,
            pad_token_id=native.tokenizer.eos_token_id)
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1]:]
        text = native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
        native.last_activity = time.monotonic()
    return {"raw_output": text, "input_tokens": int(encoded.shape[-1]),
            "output_tokens": int(output_ids.shape[-1]),
            "stop_reason": "length" if output_ids.shape[-1] >= max_new_tokens else "eos",
            "seconds": round(time.perf_counter() - started, 4), "thinking_enabled": False}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    from demo.native_qwen import NATIVE
    from recovery_v2_scoring import score_final_answer

    materials_in = read_jsonl(AUDIT / "materials" / "p2_materials.jsonl")
    if len(materials_in) != 60:
        raise SystemExit(f"expected 60 p2 materials, got {len(materials_in)}")
    system = (AUDIT / "prompts" / "system.txt").read_text(encoding="utf-8")
    template = (AUDIT / "prompts" / "completion.txt").read_text(encoding="utf-8")

    for d in (STUDY, STUDY/"materials", STUDY/"raw", STUDY/"tables"):
        d.mkdir(parents=True, exist_ok=True)

    load_s = NATIVE.load()
    tok = NATIVE.tokenizer

    tail_materials = []
    for m in materials_in:
        otail = truncate_to_tail(m["ofull"], tok, MAX_TOKENS)
        tail_materials.append({
            "question_id": m["question_id"], "subject": m["subject"],
            "question_text": m["question_text"], "reference_answer": m["reference_answer"],
            "candidates": m["candidates"], "correct_position": m["correct_position"],
            "otail": otail,
            "otail_tokens": len(tok.encode(otail, add_special_tokens=False)),
            "ofull_tokens": len(tok.encode(m["ofull"], add_special_tokens=False)),
            "o600_tokens": len(tok.encode(m["o600"], add_special_tokens=False)),
            "otail_sha256": text_hash(otail),
            "otail_equals_ofull": otail == m["ofull"],
            "otail_equals_o600": otail == m["o600"],
        })
    (STUDY/"materials"/"tail_materials.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in tail_materials), encoding="utf-8")

    raw_path = STUDY/"raw"/"tail_completion_runs.jsonl"
    done = {(r["question_id"], r["condition"]) for r in read_jsonl(raw_path)}
    pending = [m for m in tail_materials if (m["question_id"], "OTAIL_OPT_32") not in done]
    if args.limit:
        pending = pending[:args.limit]

    print(json.dumps({"status":"started","pending":len(pending),
        "model":NATIVE.model_label,"load_seconds":round(load_s,3)}, ensure_ascii=False), flush=True)
    started = time.perf_counter()
    with raw_path.open("a", encoding="utf-8") as sink:
        for idx, m in enumerate(pending, 1):
            options = "\n".join(f"{i+1}. {c}" for i, c in enumerate(m["candidates"]))
            user = (template.replace("{question_text}", m["question_text"])
                    .replace("{material_text}", m["otail"])
                    .replace("{options_text}", options))
            try:
                res = generate_once(NATIVE, system, user, 32)
            except Exception:
                traceback.print_exc(); raise
            scored = score_final_answer(res["raw_output"], m["reference_answer"])
            record = {
                "study_version": "study_retention_tail_v1", "phase": "P2_TAIL",
                "question_id": m["question_id"], "subject": m["subject"],
                "condition": "OTAIL_OPT_32", "material_key": "otail",
                "prompt": user, "prompt_hash": text_hash(user),
                "material_hash": m["otail_sha256"], "option_hash": text_hash(options),
                "config_hash": text_hash(json.dumps({"model": MODEL.as_posix(), "system": system,
                    "template": template, "max_new_tokens": 32, "thinking": False, "do_sample": False,
                    "num_beams": 1, "repetition_penalty": 1.0}, sort_keys=True)),
                "run_order": idx, "timestamp": time.time(), **res,
                "format_valid": scored["submission_valid"],
                "parseable": scored["prediction"] is not None,
                "normalized_answer": scored["prediction"].latex if scored["prediction"] is not None else None,
                "correct": scored["correct"],
                "scorer_version": "recovery_v2_scoring_20261103",
            }
            sink.write(json.dumps(record, ensure_ascii=False)+"\n"); sink.flush()
            if idx % 10 == 0 or idx == len(pending):
                print(json.dumps({"progress": idx, "total": len(pending),
                    "elapsed_s": round(time.perf_counter()-started,2),
                    "correct_so_far": sum(r["correct"] for r in read_jsonl(raw_path))}, ensure_ascii=False), flush=True)
    print(json.dumps({"status":"done","completed_total": len(read_jsonl(raw_path)),
        "elapsed_s": round(time.perf_counter()-started,2), "output": str(raw_path)}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()

