from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

import torch
import argparse


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

# Disable the NativeQwen idle reaper: it can unload the model in the gap
# between generations and leave tokenizer=None.
os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"

from demo.native_qwen import NATIVE  # noqa: E402
from readerplus.open_math import answers_equivalent, parse_math_answer  # noqa: E402


STUDY = ROOT / "study_recovery_core_v1"
DEV = STUDY / "development"
PROMPTS = STUDY / "prompts"
OUT = DEV / "completion_runs.jsonl"
DIAG_OUT = DEV / "diagnostic_runs.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def generate(system: str, user: str, max_new_tokens: int) -> dict:
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            enable_thinking=False,
        )
        encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
        generated = NATIVE.model.generate(
            input_ids=encoded,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            num_beams=1,
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    return {
        "raw_generated_text": text,
        "input_token_count": int(encoded.shape[-1]),
        "output_token_count": int(output_ids.shape[-1]),
        "stop_reason": "length" if int(output_ids.shape[-1]) >= max_new_tokens else "eos",
        "elapsed_seconds": round(time.perf_counter() - started, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    system_prompt = (PROMPTS / "system.txt").read_text(encoding="utf-8")
    template = (PROMPTS / "completion.txt").read_text(encoding="utf-8")
    questions = {r["question_id"]: r for r in read_jsonl(DEV / "questions.jsonl")}
    candidates = {r["question_id"]: r for r in read_jsonl(DEV / "candidates.jsonl")}
    controls = {r["question_id"]: r for r in read_jsonl(DEV / "control_texts.jsonl")}
    drafts = {r["question_id"]: r["raw_generated_text"] for r in read_jsonl(DEV / "initial_runs.jsonl")}
    schedule = list(csv.DictReader((DEV / "run_schedule.csv").open(encoding="utf-8")))

    done = {}
    if OUT.exists():
        for r in read_jsonl(OUT):
            done[(r["question_id"], r["condition_id"])] = r
    diag_done = {}
    if DIAG_OUT.exists():
        for r in read_jsonl(DIAG_OUT):
            diag_done[r["question_id"]] = r

    pending = [
        s for s in schedule
        if s["condition_id"] != "DIAG_OPTIONS_ONLY_32"
        and (s["question_id"], s["condition_id"]) not in done
    ]
    diag_pending = [
        s for s in schedule
        if s["condition_id"] == "DIAG_OPTIONS_ONLY_32" and s["question_id"] not in diag_done
    ]
    if args.limit:
        pending = pending[: args.limit]
        diag_pending = diag_pending[: args.limit]
    NATIVE.load()
    sink = OUT.open("a", encoding="utf-8")
    diag_sink = DIAG_OUT.open("a", encoding="utf-8")
    started = time.perf_counter()

    for idx, s in enumerate(pending, 1):
        qid = s["question_id"]
        cid = s["condition_id"]
        q = questions[qid]
        material = ""
        if s["material_type"] == "draft":
            material = drafts[qid]
        elif s["material_type"] == "control":
            material = controls[qid]["control_text"]
        options = ""
        if s["options"] == "1":
            options = "\n".join(
                f"{i + 1}. {c}" for i, c in enumerate(candidates[qid]["candidates"])
            )
        user = (
            template.replace("{question_text}", q["question_text"])
            .replace("{material_text}", material)
            .replace("{options_text}", options)
        )
        max_new = int(s["max_new_tokens"])
        res = generate(system_prompt, user, max_new)
        gold = parse_math_answer(f"Final answer: \\boxed{{{q['reference_answer']}}}")
        pred = parse_math_answer(res["raw_generated_text"])
        correct = bool(pred is not None and gold is not None and answers_equivalent(pred, gold))
        rec = {
            "question_id": qid,
            "condition_id": cid,
            "material_type": s["material_type"],
            "options": int(s["options"]),
            "max_new_tokens": max_new,
            "run_order": int(s["run_order"]),
            **res,
            "parsed_final_answer": pred.latex if pred is not None else None,
            "valid_final": pred is not None,
            "correct": correct,
            "outcome_state": "correct_valid" if correct else ("wrong_valid" if pred is not None else "no_valid_answer"),
        }
        sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
        sink.flush()
        done[(qid, cid)] = rec
        if idx % 10 == 0 or idx == len(pending):
            print(json.dumps({"progress": idx, "total": len(pending),
                              "elapsed_s": round(time.perf_counter() - started, 1)}), flush=True)

    for idx, s in enumerate(diag_pending, 1):
        qid = s["question_id"]
        options = "\n".join(
            f"{i + 1}. {c}" for i, c in enumerate(candidates[qid]["candidates"])
        )
        user = (
            template.replace("{question_text}", "")
            .replace("{material_text}", "")
            .replace("{options_text}", options)
        )
        res = generate(system_prompt, user, 32)
        q = questions[qid]
        gold = parse_math_answer(f"Final answer: \\boxed{{{q['reference_answer']}}}")
        pred = parse_math_answer(res["raw_generated_text"])
        correct = bool(pred is not None and gold is not None and answers_equivalent(pred, gold))
        rec = {"question_id": qid, "condition_id": "DIAG_OPTIONS_ONLY_32", **res,
               "valid_final": pred is not None, "correct": correct}
        diag_sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
        diag_sink.flush()
        diag_done[qid] = rec

    sink.close()
    diag_sink.close()
    print(json.dumps({"status": "done", "completion_runs": len(done), "diagnostic_runs": len(diag_done),
                      "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
