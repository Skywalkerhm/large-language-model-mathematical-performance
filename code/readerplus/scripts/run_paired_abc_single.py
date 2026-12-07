from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import torch


os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

from demo.native_qwen import NATIVE  # noqa: E402
from readerplus import ReaderV3  # noqa: E402
from readerplus.open_math import (  # noqa: E402
    OPEN_SYSTEM_PROMPT,
    answers_equivalent,
    parse_math_answer,
)
from run_paired_abc_smoke import read_jsonl, gold_answer, run_open  # noqa: E402


DATA = ROOT / "data" / "paired_math_v1" / "DEV200.jsonl"
REPORTS = ROOT / "reports"


def native_choice_once(question: str, candidates: list[str]) -> dict:
    lines = "\n".join(
        f"{index + 1}. ${candidate}$"
        for index, candidate in enumerate(candidates)
    )
    prompt = (
        f"Problem: {question}\nOptions:\n{lines}\n"
        "Return only the option number (1-4). Do not explain."
    )
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [
                {
                    "role": "system",
                    "content": "You are a careful mathematical assistant. Return only the option number.",
                },
                {"role": "user", "content": prompt},
            ],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            enable_thinking=False,
        )
        encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
        generated = NATIVE.model.generate(
            input_ids=encoded,
            max_new_tokens=8,
            do_sample=False,
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    match = re.search(r"\b([1-4])\b", text)
    return {
        "prediction": int(match.group(1)) - 1 if match else None,
        "text": text,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
    }


def native_reason_choice_once(
    question: str, candidates: list[str], max_new_tokens: int
) -> dict:
    lines = "\n".join(
        f"{index + 1}. ${candidate}$"
        for index, candidate in enumerate(candidates)
    )
    prompt = (
        f"Problem: {question}\nOptions:\n{lines}\n"
        "Solve concisely using at most 4 steps. Do not repeat the options. "
        "Your final line must be exactly `Final answer: N` with N in 1-4."
    )
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [
                {
                    "role": "system",
                    "content": "You are a careful mathematical solver. Solve and choose one option.",
                },
                {"role": "user", "content": prompt},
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
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    match = re.search(r"Final answer:\s*([1-4])", text, re.I)
    prediction = int(match.group(1)) - 1 if match else None
    return {
        "prediction": prediction,
        "text": text,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
        "truncated": int(output_ids.shape[-1]) >= max_new_tokens,
    }


def finalize_open(question: str, partial: str, max_new_tokens: int = 32) -> dict:
    system = (
        "You are finalizing your own partial solution. Infer the single most "
        "defensible final answer. Write no explanation and return exactly "
        "`Final answer: \\boxed{...}`."
    )
    prompt = f"Problem:\n{question}\n\nPartial solution:\n{partial}\n\nFinal answer only."
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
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
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    return {
        "text": text,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
    }


def finalize_choice(
    question: str,
    candidates: list[str],
    partial: str,
    max_new_tokens: int = 8,
) -> dict:
    lines = "\n".join(
        f"{index + 1}. ${candidate}$"
        for index, candidate in enumerate(candidates)
    )
    prompt = (
        f"Problem:\n{question}\nOptions:\n{lines}\n\n"
        f"Partial solution:\n{partial}\n\n"
        "Return exactly `Final answer: N` with N in 1-4."
    )
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [
                {
                    "role": "system",
                    "content": "Finalize the option choice only.",
                },
                {"role": "user", "content": prompt},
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
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    match = re.search(r"Final answer:\s*([1-4])", text, re.I)
    return {
        "text": text,
        "prediction": int(match.group(1)) - 1 if match else None,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--data", default=str(DATA))
    parser.add_argument("--tag", default="PAIRED_ABC_SINGLE_SMOKE5")
    parser.add_argument("--no-finalize", action="store_true")
    args = parser.parse_args()
    data_path = Path(args.data)
    rows = read_jsonl(data_path)[: args.limit]
    out_jsonl = REPORTS / f"{args.tag}.jsonl"
    done = {}
    if out_jsonl.exists():
        for record in read_jsonl(out_jsonl):
            done[record["id"]] = record
    pending = [row for row in rows if row["id"] not in done]
    NATIVE.load()
    reader = ReaderV3()
    sink = out_jsonl.open("a", encoding="utf-8")
    for row in pending:
        gold = gold_answer(row)
        open_result = run_open(row["question"], args.max_tokens)
        open_prediction = parse_math_answer(open_result["text"])
        strict_open_prediction = open_prediction
        strict_open_correct = bool(
            gold is not None
            and open_prediction is not None
            and answers_equivalent(open_prediction, gold)
        )
        direct = native_choice_once(row["question"], row["candidates"])
        reason = native_reason_choice_once(
            row["question"], row["candidates"], args.max_tokens
        )
        strict_reason_prediction = reason["prediction"]
        strict_reason_correct = strict_reason_prediction == row["gold_index"]
        open_finalization = None
        reason_finalization = None
        if not args.no_finalize and open_prediction is None:
            open_finalization = finalize_open(
                row["question"], open_result["text"]
            )
            open_prediction = parse_math_answer(open_finalization["text"])
            open_correct = bool(
                gold is not None
                and open_prediction is not None
                and answers_equivalent(open_prediction, gold)
            )
        else:
            open_correct = strict_open_correct
        if not args.no_finalize and reason["prediction"] is None:
            reason_finalization = finalize_choice(
                row["question"],
                row["candidates"],
                reason["text"],
            )
            reason["prediction"] = reason_finalization["prediction"]
        reader_decision, reader_input_tokens, reader_seconds = reader.score_order_with_usage(
            row["question"], row["candidates"], (0, 1, 2, 3)
        )
        record = {
                "id": row["id"],
                "subject": row["subject"],
                "gold_index": row["gold_index"],
                "candidates": row["candidates"],
                "A": {
                    **open_result,
                    "prediction": (
                        open_prediction.latex if open_prediction is not None else None
                    ),
                    "correct": open_correct,
                    "strict_correct": strict_open_correct,
                    "strict_prediction": (
                        strict_open_prediction.latex
                        if strict_open_prediction is not None
                        else None
                    ),
                    "finalization": open_finalization,
                },
                "B_direct": {
                    **direct,
                    "correct": direct["prediction"] == row["gold_index"],
                    "strict_correct": direct["prediction"] == row["gold_index"],
                },
                "B_reason": {
                    **reason,
                    "correct": reason["prediction"] == row["gold_index"],
                    "strict_correct": strict_reason_correct,
                    "strict_prediction": strict_reason_prediction,
                    "finalization": reason_finalization,
                },
                "C_reader": {
                    "prediction": reader_decision.answer_index,
                    "correct": reader_decision.answer_index == row["gold_index"],
                    "probabilities": reader_decision.probabilities,
                    "confidence": reader_decision.confidence,
                    "margin": reader_decision.margin,
                    "input_tokens": reader_input_tokens,
                    "seconds": round(reader_seconds, 4),
                },
        }
        sink.write(json.dumps(record, ensure_ascii=False) + "\n")
        sink.flush()
        done[row["id"]] = record
        print(
            json.dumps(
                {
                    "id": row["id"],
                    "A": open_correct,
                    "A_strict": strict_open_correct,
                    "B_direct": record["B_direct"]["correct"],
                    "B_reason": record["B_reason"]["correct"],
                    "B_reason_strict": strict_reason_correct,
                    "C": record["C_reader"]["correct"],
                    "B_reason_truncated": reason["truncated"],
                    "A_finalized": open_finalization is not None,
                    "B_reason_finalized": reason_finalization is not None,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    sink.close()
    records = [done[row["id"]] for row in rows if row["id"] in done]

    def count(key):
        return sum(int(row[key]["correct"]) for row in records)

    summary = {
        "count": len(records),
        "A_open_correct": count("A"),
        "A_strict_correct": sum(
            int(row["A"]["strict_correct"]) for row in records
        ),
        "B_direct_correct": count("B_direct"),
        "B_reason_correct": count("B_reason"),
        "B_reason_strict_correct": sum(
            int(row["B_reason"]["strict_correct"]) for row in records
        ),
        "C_reader_correct": count("C_reader"),
        "delta_presentation_e2e": (count("B_reason") - count("A")) / len(records),
        "delta_presentation_strict": (
            sum(int(row["B_reason"]["strict_correct"]) for row in records)
            - sum(int(row["A"]["strict_correct"]) for row in records)
        ) / len(records),
        "delta_path": (count("C_reader") - count("B_direct")) / len(records),
        "C_reader_input_tokens": sum(
            int(row["C_reader"]["input_tokens"]) for row in records
        ),
        "C_reader_seconds": round(
            sum(row["C_reader"]["seconds"] for row in records), 3
        ),
        "B_reason_truncated": sum(
            int(row["B_reason"]["truncated"]) for row in records
        ),
        "A_finalized": sum(
            int(row["A"]["finalization"] is not None) for row in records
        ),
        "B_reason_finalized": sum(
            int(row["B_reason"]["finalization"] is not None)
            for row in records
        ),
    }
    output = {
        "date": "2026-10-27",
        "task": "single-order paired A/B/C smoke",
        "data": str(data_path),
        "protocol": {
            "same_candidate_order": True,
            "max_tokens": args.max_tokens,
            "A": "Native open generation",
            "B_direct": "Native option label only",
            "B_reason": "Native 4-step solution then option label",
            "C_reader": "ReaderV3 single-order score on the same order",
            "accuracy": {
                "strict": "no finalization; original output must parse and be correct",
                "e2e": "finalization allowed; parse failure counted incorrect",
            },
        },
        "summary": summary,
        "records": records,
    }
    out = REPORTS / f"{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
