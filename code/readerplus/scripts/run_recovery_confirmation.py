from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

import torch


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(SEMSTATE))

os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"

from demo.native_qwen import NATIVE  # noqa: E402
from recovery_v2_scoring import score_final_answer  # noqa: E402


STUDY = ROOT / "study_recovery_confirm_v1"
DEV = STUDY / "development"
PROMPTS = STUDY / "prompts"
CHECKS = STUDY / "checks"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generate_once(system: str, user: str, max_new_tokens: int) -> dict:
    started = time.perf_counter()
    with NATIVE.lock:
        NATIVE.last_activity = time.monotonic()
        batch = NATIVE.tokenizer.apply_chat_template(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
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
            repetition_penalty=1.0,
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
        NATIVE.last_activity = time.monotonic()
    output_tokens = int(output_ids.shape[-1])
    return {
        "raw_generated_text": text,
        "input_token_count": int(encoded.shape[-1]),
        "output_token_count": output_tokens,
        "stop_reason": "length" if output_tokens >= max_new_tokens else "eos",
        "elapsed_seconds": round(time.perf_counter() - started, 4),
        "thinking_enabled": False,
    }


def generate_with_retry(system: str, user: str, max_new_tokens: int) -> tuple[dict, list[str]]:
    errors = []
    for attempt in range(1, 4):
        try:
            result = generate_once(system, user, max_new_tokens)
            result["technical_attempt"] = attempt
            return result, errors
        except Exception as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            if attempt == 3:
                raise RuntimeError("technical failure after 3 attempts: " + " | ".join(errors))
            time.sleep(1.0)
    raise AssertionError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode", choices=("smoke", "primary", "sensitivity"), required=True
    )
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    if args.mode == "smoke":
        schedule_path = CHECKS / "smoke_schedule.csv"
        output_path = CHECKS / "smoke_runs.jsonl"
    elif args.mode == "primary":
        if not (CHECKS / "smoke_check.json").exists():
            raise RuntimeError("smoke check missing")
        smoke_check = json.loads(
            (CHECKS / "smoke_check.json").read_text(encoding="utf-8")
        )
        if smoke_check.get("status") != "pass":
            raise RuntimeError("smoke check failed")
        schedule_path = DEV / "schedule_primary.csv"
        output_path = DEV / "primary_runs.jsonl"
    else:
        schedule_path = DEV / "schedule_sensitivity.csv"
        output_path = DEV / "sensitivity_runs.jsonl"

    questions = {
        row["question_id"]: row for row in read_jsonl(DEV / "questions.jsonl")
    }
    candidates = {
        row["question_id"]: row for row in read_jsonl(DEV / "candidates.jsonl")
    }
    drafts = {
        row["question_id"]: row["raw_generated_text"]
        for row in read_jsonl(DEV / "initial_runs.jsonl")
    }
    system = (PROMPTS / "system.txt").read_text(encoding="utf-8")
    template = (PROMPTS / "completion.txt").read_text(encoding="utf-8")
    schedule = list(csv.DictReader(schedule_path.open(encoding="utf-8")))
    if args.limit:
        schedule = schedule[: args.limit]
    existing = read_jsonl(output_path)
    done = {(row["question_id"], row["condition_id"]) for row in existing}
    pending = [
        row
        for row in schedule
        if (row["question_id"], row["condition_id"]) not in done
    ]

    load_seconds = NATIVE.load()
    print(
        json.dumps(
            {
                "status": "started",
                "mode": args.mode,
                "pending": len(pending),
                "already_done": len(done),
                "model": NATIVE.model_label,
                "load_seconds": round(load_seconds, 3),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    started = time.perf_counter()
    valid_count = sum(bool(row.get("valid_final")) for row in existing)
    with output_path.open("a", encoding="utf-8") as sink:
        for index, row in enumerate(pending, 1):
            qid = row["question_id"]
            question = questions[qid]
            material = drafts[qid] if row["material_type"] == "draft" else ""
            options = ""
            if row["options"] == "1":
                options = "\n".join(
                    f"{i + 1}. {value}"
                    for i, value in enumerate(candidates[qid]["candidates"])
                )
            user = (
                template.replace("{question_text}", question["question_text"])
                .replace("{material_text}", material)
                .replace("{options_text}", options)
            )
            try:
                result, attempts = generate_with_retry(
                    system, user, int(row["max_new_tokens"])
                )
            except Exception:
                traceback.print_exc()
                raise
            scored = score_final_answer(
                result["raw_generated_text"], question["reference_answer"]
            )
            prediction = scored["prediction"]
            record = {
                "study_version": "study_recovery_confirm_v1",
                "source_mode": args.mode,
                "question_id": qid,
                "subject": question["subject"],
                "draft_class": question["draft_class"],
                "condition_id": row["condition_id"],
                "material_type": row["material_type"],
                "options": int(row["options"]),
                "max_new_tokens": int(row["max_new_tokens"]),
                "run_order": int(row["run_order"]),
                "prompt_sha256": text_hash(user),
                "model_revision_hash": digest(MODEL / "model.safetensors.index.json"),
                "tokenizer_revision_hash": digest(MODEL / "tokenizer.json"),
                **result,
                "technical_attempts": attempts,
                "submission_valid": scored["submission_valid"],
                "answer_line_only": scored["answer_line_only"],
                "final_answer_text": scored["final_answer_text"],
                "parsed_final_answer": (
                    prediction.latex if prediction is not None else None
                ),
                "valid_final": prediction is not None,
                "correct": scored["correct"],
                "outcome_state": scored["outcome_state"],
            }
            sink.write(json.dumps(record, ensure_ascii=False) + "\n")
            sink.flush()
            valid_count += int(record["valid_final"])
            if index % 20 == 0 or index == len(pending):
                print(
                    json.dumps(
                        {
                            "progress": index,
                            "total": len(pending),
                            "elapsed_s": round(time.perf_counter() - started, 2),
                            "valid_so_far": valid_count,
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
    print(
        json.dumps(
            {
                "status": "done",
                "mode": args.mode,
                "completed_total": len(done) + len(pending),
                "elapsed_s": round(time.perf_counter() - started, 2),
                "output": str(output_path),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
