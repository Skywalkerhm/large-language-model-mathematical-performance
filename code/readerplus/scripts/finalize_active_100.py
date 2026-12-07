from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
import torch


os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))
sys.path.insert(0, str(ROOT / "scripts"))

from readerplus.open_math import (  # noqa: E402
    ParsedMathAnswer,
    answers_equivalent,
    parse_math_answer,
    select_plurality,
)


REPORTS = ROOT / "reports"
NATIVE_SOURCE = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER.jsonl"
NATIVE_OUT_JSONL = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER_FINAL.jsonl"
NATIVE_OUT_JSON = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER_FINAL.json"
DEEPSEEK_SOURCE = REPORTS / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK.jsonl"
DEEPSEEK_OUT_JSONL = REPORTS / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK_FINAL.jsonl"
DEEPSEEK_OUT_JSON = REPORTS / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK_FINAL.json"
KEYFILE = WORKSPACE / "key.rtf"
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
FINAL_TOKENS = 32


FINAL_SYSTEM_PROMPT = (
    "You are finalizing your own partial mathematical attempt. Use the problem "
    "and partial work to infer the single most defensible final answer. Do not "
    "write an explanation. Return exactly `\\boxed{answer}`. If the partial work "
    "is insufficient, return exactly `\\boxed{UNDETERMINED}`."
)


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def answer_record(answer: ParsedMathAnswer | None) -> dict | None:
    if answer is None:
        return None
    return {
        "raw": answer.raw,
        "latex": answer.latex,
        "canonical": answer.canonical,
        "parse_method": answer.parse_method,
    }


def final_prompt(question: str, draft: str) -> str:
    return (
        f"Problem:\n{question}\n\n"
        f"Partial solution:\n{draft}\n\n"
        "Return only one boxed final answer."
    )


def read_key() -> str:
    raw = KEYFILE.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"sk-[A-Za-z0-9]{32}", raw)
    if not match:
        raise SystemExit("DeepSeek key not found")
    return match.group(0)


def deepseek_finalize(key: str, question: str, draft: str) -> dict:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": FINAL_SYSTEM_PROMPT},
            {"role": "user", "content": final_prompt(question, draft)},
        ],
        "temperature": 0,
        "max_tokens": FINAL_TOKENS,
        "stream": False,
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    last_error = None
    for attempt in range(6):
        try:
            started = time.perf_counter()
            response = requests.post(
                URL, headers=headers, json=payload, timeout=90
            )
            latency = time.perf_counter() - started
            if response.status_code == 429 or 500 <= response.status_code < 600:
                last_error = f"HTTP {response.status_code}: {response.text[:160]}"
                time.sleep(min(30, 2 ** attempt + 1))
                continue
            response.raise_for_status()
            body = response.json()
            choice = body["choices"][0]
            content = (choice.get("message") or {}).get("content") or ""
            usage = body.get("usage") or {}
            return {
                "ok": True,
                "content": content,
                "model": body.get("model"),
                "finish_reason": choice.get("finish_reason"),
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "latency": round(latency, 4),
                "attempts": attempt + 1,
            }
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(min(30, 2 ** attempt + 1))
    return {
        "ok": False,
        "content": "",
        "model": None,
        "finish_reason": None,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "latency": 0.0,
        "attempts": 6,
        "error": last_error,
    }


def run_deepseek() -> None:
    records = read_jsonl(DEEPSEEK_SOURCE)
    existing = {}
    if DEEPSEEK_OUT_JSONL.exists():
        existing = {
            record["id"]: record for record in read_jsonl(DEEPSEEK_OUT_JSONL)
        }
    jobs = []
    for record in records:
        if record["id"] in existing:
            continue
        for index, sample in enumerate(record["samples"]):
            if parse_math_answer(sample["content"]) is None:
                jobs.append((record, index, sample))
    key = read_key()
    results = {}
    started = time.perf_counter()
    if jobs:
        with ThreadPoolExecutor(max_workers=16) as pool:
            futures = {
                pool.submit(
                    deepseek_finalize, key, record["question"], sample["content"]
                ): (record["id"], index)
                for record, index, sample in jobs
            }
            completed = 0
            for future in as_completed(futures):
                question_id, index = futures[future]
                results[(question_id, index)] = future.result()
                completed += 1
                if completed % 80 == 0 or completed == len(jobs):
                    print(
                        json.dumps(
                            {
                                "arm": "deepseek",
                                "finalize_calls_done": completed,
                                "finalize_calls_total": len(jobs),
                                "elapsed_s": round(time.perf_counter() - started, 1),
                            }
                        ),
                        flush=True,
                    )

    output = DEEPSEEK_OUT_JSONL.open("a", encoding="utf-8")
    finalized_records = []
    for record in records:
        if record["id"] in existing:
            finalized_records.append(existing[record["id"]])
            continue
        parsed_samples = []
        samples = []
        extra_prompt_tokens = 0
        extra_completion_tokens = 0
        extra_seconds = 0.0
        for index, sample in enumerate(record["samples"]):
            parsed = parse_math_answer(sample["content"])
            finalization = None
            if parsed is None:
                finalization = results[(record["id"], index)]
                parsed = parse_math_answer(finalization["content"])
                extra_prompt_tokens += finalization["prompt_tokens"]
                extra_completion_tokens += finalization["completion_tokens"]
                extra_seconds += finalization["latency"]
            parsed_samples.append(parsed)
            samples.append(
                {
                    **sample,
                    "finalization": finalization,
                    "final_answer": answer_record(parsed),
                }
            )
        answer, clusters, resolved = select_plurality(parsed_samples)
        final_record = {
            **record,
            "samples": samples,
            "answer": answer_record(answer),
            "clusters": clusters,
            "resolved": resolved,
            "finalization_prompt_tokens": extra_prompt_tokens,
            "finalization_completion_tokens": extra_completion_tokens,
            "finalization_seconds": round(extra_seconds, 4),
            "total_input_tokens": record["input_tokens"] + extra_prompt_tokens,
            "total_generated_tokens": record["generated_tokens"]
            + extra_completion_tokens,
            "total_seconds": round(record["seconds"] + extra_seconds, 4),
        }
        output.write(json.dumps(final_record, ensure_ascii=False) + "\n")
        output.flush()
        finalized_records.append(final_record)
    output.close()

    summary = {
        "task": "DeepSeek active solve finalized from the same four drafts",
        "requested_model": MODEL,
        "actual_models": sorted(
            {
                sample["model"]
                for record in finalized_records
                for sample in record["samples"]
                if sample.get("model")
            }
        ),
        "count": len(finalized_records),
        "samples_per_question": 4,
        "finalize_calls": len(jobs),
        "input_tokens": sum(record["total_input_tokens"] for record in finalized_records),
        "generated_tokens": sum(
            record["total_generated_tokens"] for record in finalized_records
        ),
        "api_latency_sum_seconds": round(
            sum(record["total_seconds"] for record in finalized_records), 3
        ),
        "wall_seconds": round(time.perf_counter() - started, 3),
        "records": finalized_records,
    }
    DEEPSEEK_OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "count": summary["count"],
                "finalize_calls": summary["finalize_calls"],
                "input_tokens": summary["input_tokens"],
                "generated_tokens": summary["generated_tokens"],
                "wall_seconds": summary["wall_seconds"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {DEEPSEEK_OUT_JSON}")


@torch.inference_mode()
def generate_native_finalizations(
    native, records: list[dict], max_new_tokens: int
) -> list[list[dict]]:
    all_outputs = []
    for record in records:
        token_lists = []
        for draft in record["drafts"]:
            messages = [
                {"role": "system", "content": FINAL_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": final_prompt(record["question"], draft["text"]),
                },
            ]
            encoded = native.tokenizer.apply_chat_template(
                messages,
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            if hasattr(encoded, "keys"):
                encoded = encoded["input_ids"]
            if hasattr(encoded, "tolist"):
                encoded = encoded.tolist()
            token_lists.append(encoded)
        native.tokenizer.padding_side = "left"
        if native.tokenizer.pad_token_id is None:
            native.tokenizer.pad_token = native.tokenizer.eos_token
        batch = native.tokenizer.pad(
            {"input_ids": token_lists},
            padding=True,
            return_tensors="pt",
        )
        encoded = batch["input_ids"].to("cuda")
        attention_mask = batch["attention_mask"].to("cuda")
        seed_material = hashlib.sha256(
            f"finalize:{record['id']}".encode("utf-8")
        ).hexdigest()
        torch.manual_seed(int(seed_material[:16], 16) % (2**63 - 1))
        started = time.perf_counter()
        generated = native.model.generate(
            input_ids=encoded,
            attention_mask=attention_mask,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=native.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        seconds = time.perf_counter() - started
        output_ids = generated[:, encoded.shape[-1] :]
        texts = [
            native.tokenizer.decode(row, skip_special_tokens=True).strip()
            for row in output_ids
        ]
        all_outputs.append(
            [
                {
                    "content": text,
                    "prompt_tokens": int(mask.sum().item()),
                    "completion_tokens": int(
                        (row != native.tokenizer.pad_token_id).sum().item()
                    ),
                    "seconds": round(seconds, 4) if index == 0 else 0.0,
                }
                for index, (text, mask, row) in enumerate(
                    zip(texts, attention_mask, output_ids)
                )
            ]
        )
        print(
            json.dumps(
                {
                    "arm": "native",
                    "finalized_questions": len(all_outputs),
                    "total": len(records),
                    "last_seconds": round(seconds, 3),
                }
            ),
            flush=True,
        )
    return all_outputs


def run_native() -> None:
    from demo.native_qwen import NATIVE
    from readerplus import ReaderV3
    from run_native_reader_active_100 import (
        extract_operator_answer,
        run_operator,
        score_with_reader,
    )

    records = [record for record in read_jsonl(NATIVE_SOURCE)]
    existing = {}
    if NATIVE_OUT_JSONL.exists():
        existing = {
            record["id"]: record for record in read_jsonl(NATIVE_OUT_JSONL)
        }
    pending = [record for record in records if record["id"] not in existing]
    NATIVE.load()
    reader = ReaderV3()
    output = NATIVE_OUT_JSONL.open("a", encoding="utf-8")
    for pending_index, record in enumerate(pending, 1):
        finalizations = generate_native_finalizations(
            NATIVE, [record], FINAL_TOKENS
        )[0]
        parsed = []
        drafts = []
        extra_input_tokens = 0
        extra_generated_tokens = 0
        extra_seconds = 0.0
        for draft, finalization in zip(record["drafts"], finalizations):
            parsed_answer = parse_math_answer(draft["text"])
            final_answer = parsed_answer
            if final_answer is None:
                final_answer = parse_math_answer(finalization["content"])
                extra_input_tokens += finalization["prompt_tokens"]
                extra_generated_tokens += finalization["completion_tokens"]
                extra_seconds += finalization["seconds"]
            parsed.append(final_answer)
            drafts.append(
                {
                    **draft,
                    "finalization": finalization,
                    "final_answer": answer_record(final_answer),
                }
            )
        slots = [
            answer.latex if answer is not None else "[NO VALID FINAL ANSWER]"
            for answer in parsed
        ]
        native_answer, native_clusters, native_resolved = select_plurality(parsed)
        reader_result = score_with_reader(reader, record["question"], slots, parsed)
        operator_result = record["operator"]
        operator_answer = operator_result.get("answer")
        if operator_answer is not None:
            operator_answer = parse_math_answer(
                f"Final answer: \\boxed{{{operator_answer['latex']}}}"
            )
        final_answer = (
            operator_answer if operator_answer is not None else reader_result["answer"]
        )
        final_record = {
            **record,
            "drafts": drafts,
            "native": {
                "answer": answer_record(native_answer),
                "clusters": native_clusters,
                "resolved": native_resolved,
                "input_tokens": record["native"]["input_tokens"]
                + extra_input_tokens,
                "generated_tokens": record["native"]["generated_tokens"]
                + extra_generated_tokens,
                "seconds": round(
                    record["native"]["seconds"] + extra_seconds,
                    4,
                ),
            },
            "readerplus": {
                "answer": answer_record(reader_result["answer"]),
                "probabilities": reader_result["probabilities"],
                "clusters": reader_result["clusters"],
                "tie": reader_result["tie"],
                "input_tokens": reader_result["input_tokens"],
                "seconds": reader_result["seconds"],
            },
            "readerplus_operator": {
                "answer": answer_record(final_answer),
                "applied": operator_answer is not None,
            },
            "finalization": {
                "prompt_tokens": extra_input_tokens,
                "generated_tokens": extra_generated_tokens,
            },
        }
        output.write(json.dumps(final_record, ensure_ascii=False) + "\n")
        output.flush()
        print(
            json.dumps(
                {
                    "arm": "native_finalize",
                    "progress": pending_index,
                    "total": len(pending),
                }
            ),
            flush=True,
        )
    output.close()

    all_records = {
        record["id"]: record for record in read_jsonl(NATIVE_OUT_JSONL)
    }
    ordered = [all_records[record["id"]] for record in records]
    summary = {
        "task": "4B Native active solve, four drafts, finalized answers",
        "count": len(ordered),
        "samples_per_question": 4,
        "max_reasoning_tokens": 512,
        "max_finalize_tokens": FINAL_TOKENS,
        "native_input_tokens": sum(record["native"]["input_tokens"] for record in ordered),
        "native_generated_tokens": sum(
            record["native"]["generated_tokens"] for record in ordered
        ),
        "reader_input_tokens": sum(
            record["readerplus"]["input_tokens"] for record in ordered
        ),
        "operator_input_tokens": sum(
            record["operator"]["input_tokens"] for record in ordered
        ),
        "operator_generated_tokens": sum(
            record["operator"]["generated_tokens"] for record in ordered
        ),
        "records": ordered,
    }
    NATIVE_OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"count": len(ordered)}, indent=2))
    print(f"wrote {NATIVE_OUT_JSON}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=("deepseek", "native"))
    args = parser.parse_args()
    if args.arm == "deepseek":
        run_deepseek()
    else:
        run_native()


if __name__ == "__main__":
    main()
