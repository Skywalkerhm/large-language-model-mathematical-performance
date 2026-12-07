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


AUDIT = ROOT / "mechanism_audit_v2"
MATERIALS = AUDIT / "materials"
RAW = AUDIT / "raw"
CHECKS = AUDIT / "checks"
PROMPTS = AUDIT / "prompts"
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
        "raw_output": text,
        "input_tokens": int(encoded.shape[-1]),
        "output_tokens": output_tokens,
        "stop_reason": "length" if output_tokens >= max_new_tokens else "eos",
        "seconds": round(time.perf_counter() - started, 4),
        "thinking_enabled": False,
    }


def generate_with_retry(system: str, user: str, max_new_tokens: int) -> tuple[dict, list[dict]]:
    attempts = []
    for attempt in range(1, 4):
        try:
            result = generate_once(system, user, max_new_tokens)
            attempts.append({"retry_index": attempt, "ok": True, "error": None})
            result["retry_index"] = attempt
            result["attempts"] = attempts
            return result, attempts
        except Exception as exc:
            attempts.append(
                {
                    "retry_index": attempt,
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            if attempt == 3:
                raise RuntimeError(json.dumps(attempts, ensure_ascii=False))
            time.sleep(1.0)
    raise AssertionError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("smoke", "full"), required=True)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    schedule_path = (
        CHECKS / "p2_smoke_schedule.csv"
        if args.mode == "smoke"
        else MATERIALS / "p2_schedule_full.csv"
    )
    output_path = (
        RAW / "p2_smoke_runs.jsonl"
        if args.mode == "smoke"
        else RAW / "p2_completion_runs.jsonl"
    )
    if args.mode == "full":
        check_path = CHECKS / "p2_smoke_check.json"
        if not check_path.exists():
            raise RuntimeError("P2 smoke check missing")
        check = json.loads(check_path.read_text(encoding="utf-8"))
        if check.get("status") != "pass":
            raise RuntimeError("P2 smoke check failed")
    materials = {
        row["question_id"]: row
        for row in read_jsonl(MATERIALS / "p2_materials.jsonl")
    }
    system = (PROMPTS / "system.txt").read_text(encoding="utf-8")
    template = (PROMPTS / "completion.txt").read_text(encoding="utf-8")
    schedule = list(csv.DictReader(schedule_path.open(encoding="utf-8")))
    if args.limit:
        schedule = schedule[: args.limit]
    existing = read_jsonl(output_path)
    done = {(row["question_id"], row["condition"]): row for row in existing}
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
    valid_count = sum(bool(row.get("correct")) for row in existing)
    with output_path.open("a", encoding="utf-8") as sink:
        for index, row in enumerate(pending, 1):
            source = materials[row["question_id"]]
            material = source[row["material_key"]]
            options = "\n".join(
                f"{i + 1}. {candidate}"
                for i, candidate in enumerate(source["candidates"])
            )
            user = (
                template.replace("{question_text}", source["question_text"])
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
                result["raw_output"], source["reference_answer"]
            )
            prediction = scored["prediction"]
            record = {
                "study_version": "mechanism_audit_v2",
                "phase": "P2",
                "question_id": row["question_id"],
                "subject": row["subject"],
                "condition": row["condition_id"],
                "material_key": row["material_key"],
                "prompt": user,
                "prompt_hash": text_hash(user),
                "material_hash": text_hash(material),
                "option_hash": text_hash(options),
                "config_hash": text_hash(
                    json.dumps(
                        {
                            "model": MODEL.as_posix(),
                            "system": system,
                            "template": template,
                            "max_new_tokens": 32,
                            "thinking": False,
                            "do_sample": False,
                            "num_beams": 1,
                            "repetition_penalty": 1.0,
                        },
                        sort_keys=True,
                    )
                ),
                "run_order": int(row["run_order"]),
                "timestamp": time.time(),
                **result,
                "format_valid": scored["submission_valid"],
                "parseable": prediction is not None,
                "normalized_answer": (
                    prediction.latex if prediction is not None else None
                ),
                "correct": scored["correct"],
                "scorer_version": "recovery_v2_scoring_20261103",
            }
            sink.write(json.dumps(record, ensure_ascii=False) + "\n")
            sink.flush()
            valid_count += int(record["correct"])
            if index % 15 == 0 or index == len(pending):
                print(
                    json.dumps(
                        {
                            "progress": index,
                            "total": len(pending),
                            "elapsed_s": round(time.perf_counter() - started, 2),
                            "correct_so_far": valid_count,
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
