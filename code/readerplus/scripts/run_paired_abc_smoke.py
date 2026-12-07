from __future__ import annotations

import argparse
import json
import os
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


DATA = ROOT / "data" / "paired_math_v1" / "DEV200.jsonl"
REPORTS = ROOT / "reports"
ORDERS = ((0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2))


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def gold_answer(row: dict):
    # Prefer the normalized candidate at gold_index; the raw boxed_answer can
    # contain formatting (commas, ratios) that the parser rejects.
    candidates = row.get("candidates")
    if candidates:
        latex = candidates[row["gold_index"]]
    else:
        latex = row["boxed_answer"]
    return parse_math_answer(f"Final answer: \\boxed{{{latex}}}")


def run_open(question: str, max_new_tokens: int) -> dict:
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [
                {"role": "system", "content": OPEN_SYSTEM_PROMPT},
                {"role": "user", "content": question},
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


def run_native_choice(question: str, candidates: list[str]) -> dict:
    order_results = []
    votes = []
    for order in ORDERS:
        ordered = [candidates[index] for index in order]
        result = _run_native_choice_once(question, ordered)
        local = result["prediction"]
        original = order[local] if local is not None else None
        result["prediction"] = original
        order_results.append(result)
        if original is not None:
            votes.append(original)
    counts = {}
    for vote in votes:
        counts[vote] = counts.get(vote, 0) + 1
    if counts:
        top = max(counts.values())
        winners = [key for key, value in counts.items() if value == top]
        prediction = winners[0] if len(winners) == 1 else None
    else:
        prediction = None
    return {
        "prediction": prediction,
        "votes": votes,
        "orders": order_results,
        "input_tokens": sum(result["input_tokens"] for result in order_results),
        "generated_tokens": sum(
            result["generated_tokens"] for result in order_results
        ),
        "seconds": round(sum(result["seconds"] for result in order_results), 4),
    }


def _run_native_choice_once(question: str, candidates: list[str]) -> dict:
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
    match = __import__("re").search(r"\b([1-4])\b", text)
    prediction = int(match.group(1)) - 1 if match else None
    return {
        "prediction": prediction,
        "text": text,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
    }


def run_native_reason_choice(
    question: str, candidates: list[str], max_new_tokens: int
) -> dict:
    order_results = []
    votes = []
    for order in ORDERS:
        ordered = [candidates[index] for index in order]
        lines = "\n".join(
            f"{index + 1}. ${candidate}$"
            for index, candidate in enumerate(ordered)
        )
        prompt = (
            f"Problem: {question}\nOptions:\n{lines}\n"
            "Solve the problem. Write a concise derivation, then choose exactly "
            "one option. Your last line must be `Final answer: N` with N in 1-4."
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
            encoded = (
                batch["input_ids"]
                if hasattr(batch, "keys")
                else batch
            ).to("cuda")
            generated = NATIVE.model.generate(
                input_ids=encoded,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                pad_token_id=NATIVE.tokenizer.eos_token_id,
            )
            torch.cuda.synchronize()
            output_ids = generated[0, encoded.shape[-1] :]
            text = NATIVE.tokenizer.decode(
                output_ids, skip_special_tokens=True
            ).strip()
        match = __import__("re").search(
            r"Final answer:\s*([1-4])", text, __import__("re").I
        )
        local = int(match.group(1)) - 1 if match else None
        original = order[local] if local is not None else None
        order_results.append(
            {
                "order": order,
                "local_prediction": local,
                "prediction": original,
                "text": text,
                "input_tokens": int(encoded.shape[-1]),
                "generated_tokens": int(output_ids.shape[-1]),
                "seconds": round(time.perf_counter() - started, 4),
            }
        )
        if original is not None:
            votes.append(original)
    counts = {}
    for vote in votes:
        counts[vote] = counts.get(vote, 0) + 1
    if counts:
        top = max(counts.values())
        winners = [key for key, value in counts.items() if value == top]
        majority_prediction = winners[0] if len(winners) == 1 else None
    else:
        majority_prediction = None
    return {
        "prediction": majority_prediction,
        "votes": votes,
        "orders": order_results,
        "input_tokens": sum(item["input_tokens"] for item in order_results),
        "generated_tokens": sum(
            item["generated_tokens"] for item in order_results
        ),
        "seconds": round(
            sum(item["seconds"] for item in order_results), 4
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--open-max-tokens", type=int, default=512)
    parser.add_argument("--choice-reason-tokens", type=int, default=256)
    parser.add_argument("--tag", default="PAIRED_ABC_SMOKE5")
    args = parser.parse_args()
    rows = read_jsonl(DATA)[: args.limit]
    NATIVE.load()
    reader = ReaderV3()
    records = []
    for row in rows:
        gold = gold_answer(row)
        open_result = run_open(row["question"], args.open_max_tokens)
        open_prediction = parse_math_answer(open_result["text"])
        open_correct = bool(
            gold is not None
            and open_prediction is not None
            and answers_equivalent(open_prediction, gold)
        )
        native_choice = run_native_choice(
            row["question"], row["candidates"]
        )
        native_reason_choice = run_native_reason_choice(
            row["question"],
            row["candidates"],
            args.choice_reason_tokens,
        )
        reader_decision = reader.score(row["question"], row["candidates"])
        reader_orders = []
        for order in ORDERS:
            decision = reader.score_order(
                row["question"], row["candidates"], order
            )
            reader_orders.append(
                {
                    "order": order,
                    "prediction": decision.answer_index,
                    "correct": decision.answer_index == row["gold_index"],
                    "probabilities": decision.probabilities,
                }
            )
        records.append(
            {
                "id": row["id"],
                "subject": row["subject"],
                "question": row["question"],
                "candidates": row["candidates"],
                "gold_index": row["gold_index"],
                "A": {
                    **open_result,
                    "prediction": (
                        open_prediction.latex if open_prediction is not None else None
                    ),
                    "correct": open_correct,
                },
                "B": {
                    **native_choice,
                    "correct": native_choice["prediction"] == row["gold_index"],
                    "order_correct": [
                        item["prediction"] == row["gold_index"]
                        for item in native_choice["orders"]
                    ],
                },
                "B_reason": {
                    **native_reason_choice,
                    "correct": (
                        native_reason_choice["prediction"] == row["gold_index"]
                    ),
                    "order_correct": [
                        item["prediction"] == row["gold_index"]
                        for item in native_reason_choice["orders"]
                    ],
                },
                "C": {
                    "prediction": reader_decision.answer_index,
                    "correct": reader_decision.answer_index == row["gold_index"],
                    "probabilities": reader_decision.probabilities,
                    "confidence": reader_decision.confidence,
                    "margin": reader_decision.margin,
                    "order_mean_correct": sum(
                        int(item["correct"]) for item in reader_orders
                    )
                    / len(reader_orders),
                    "orders": reader_orders,
                },
            }
        )
        print(
            json.dumps(
                {
                    "id": row["id"],
                    "A": records[-1]["A"]["correct"],
                    "B": records[-1]["B"]["correct"],
                    "B_reason": records[-1]["B_reason"]["correct"],
                    "C": records[-1]["C"]["correct"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    summary = {
        "count": len(records),
        "A_open_correct": sum(int(row["A"]["correct"]) for row in records),
        "B_direct_majority_correct": sum(
            int(row["B"]["correct"]) for row in records
        ),
        "B_direct_order_mean_accuracy": (
            sum(
                sum(row["B"]["order_correct"])
                for row in records
            )
            / (len(records) * len(ORDERS))
        ),
        "B_reason_majority_correct": sum(
            int(row["B_reason"]["correct"]) for row in records
        ),
        "B_reason_order_mean_accuracy": (
            sum(
                sum(row["B_reason"]["order_correct"])
                for row in records
            )
            / (len(records) * len(ORDERS))
        ),
        "C_reader_avg_correct": sum(
            int(row["C"]["correct"]) for row in records
        ),
        "C_reader_order_mean_accuracy": (
            sum(row["C"]["order_mean_correct"] for row in records)
            / len(records)
        ),
        "delta_presentation": (
            sum(
                sum(row["B_reason"]["order_correct"]) / len(ORDERS)
                - int(row["A"]["correct"])
                for row in records
            )
            / len(records)
        ),
        "delta_path": (
            sum(
                row["C"]["order_mean_correct"]
                - sum(row["B"]["order_correct"]) / len(ORDERS)
                for row in records
            )
            / len(records)
        ),
    }
    output = {
        "date": "2026-10-27",
        "task": "paired A/B/C smoke on MATH test",
        "data": str(DATA.relative_to(ROOT)).replace("\\", "/"),
        "summary": summary,
        "records": records,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
