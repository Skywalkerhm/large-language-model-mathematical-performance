from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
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
from run_paired_abc_smoke import read_jsonl  # noqa: E402


DATA = ROOT / "data" / "paired_math_v1" / "PILOT20.jsonl"
REPORTS = ROOT / "reports"
ORDERS = ((0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2))


def native_pick(question: str, candidates: list[str], order) -> dict:
    ordered = [candidates[index] for index in order]
    lines = "\n".join(
        f"{index + 1}. ${candidate}$"
        for index, candidate in enumerate(ordered)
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
    local = int(match.group(1)) - 1 if match else None
    original = order[local] if local is not None else None
    return {
        "order": order,
        "local_prediction": local,
        "prediction": original,
        "text": text,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--data", default=str(DATA))
    parser.add_argument("--tag", default="PAIRED_ORDER_ROBUSTNESS_20")
    args = parser.parse_args()
    rows = read_jsonl(Path(args.data))[: args.limit]
    NATIVE.load()
    reader = ReaderV3()
    records = []
    for row in rows:
        gold = row["gold_index"]
        b_orders = [
            native_pick(row["question"], row["candidates"], order)
            for order in ORDERS
        ]
        c_orders = []
        for order in ORDERS:
            decision = reader.score_order(
                row["question"], row["candidates"], order
            )
            c_orders.append(
                {
                    "order": order,
                    "prediction": decision.answer_index,
                    "correct": decision.answer_index == gold,
                    "confidence": decision.confidence,
                    "margin": decision.margin,
                    "probabilities": decision.probabilities,
                }
            )
        records.append(
            {
                "id": row["id"],
                "subject": row["subject"],
                "gold_index": gold,
                "candidates": row["candidates"],
                "B_direct": {
                    "orders": b_orders,
                    "order_correct": [
                        item["prediction"] == gold for item in b_orders
                    ],
                    "local_position_consistent": len(
                        {item["local_prediction"] for item in b_orders}
                    )
                    == 1,
                },
                "C_reader": {
                    "orders": c_orders,
                    "order_correct": [
                        item["correct"] for item in c_orders
                    ],
                    "prediction_consistent": len(
                        {item["prediction"] for item in c_orders}
                    )
                    == 1,
                },
            }
        )
        print(
            json.dumps(
                {
                    "id": row["id"],
                    "B_local_consistent": records[-1]["B_direct"][
                        "local_position_consistent"
                    ],
                    "B_order_correct": sum(
                        records[-1]["B_direct"]["order_correct"]
                    ),
                    "C_consistent": records[-1]["C_reader"][
                        "prediction_consistent"
                    ],
                    "C_order_correct": sum(
                        records[-1]["C_reader"]["order_correct"]
                    ),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )

    def order_accuracy(arm: str) -> float:
        return sum(
            sum(record[arm]["order_correct"]) for record in records
        ) / (len(records) * len(ORDERS))

    by_order_b = [
        sum(record["B_direct"]["order_correct"][index] for record in records)
        / len(records)
        for index in range(len(ORDERS))
    ]
    by_order_c = [
        sum(record["C_reader"]["order_correct"][index] for record in records)
        / len(records)
        for index in range(len(ORDERS))
    ]
    summary = {
        "count": len(records),
        "B_direct_order_mean_accuracy": order_accuracy("B_direct"),
        "C_reader_order_mean_accuracy": order_accuracy("C_reader"),
        "B_direct_by_order_accuracy": by_order_b,
        "C_reader_by_order_accuracy": by_order_c,
        "B_local_position_consistency_rate": sum(
            int(record["B_direct"]["local_position_consistent"])
            for record in records
        )
        / len(records),
        "C_prediction_consistency_rate": sum(
            int(record["C_reader"]["prediction_consistent"])
            for record in records
        )
        / len(records),
        "B_local_position_distribution": dict(
            Counter(
                item["local_prediction"]
                for record in records
                for item in record["B_direct"]["orders"]
            )
        ),
        "C_prediction_distribution": dict(
            Counter(
                item["prediction"]
                for record in records
                for item in record["C_reader"]["orders"]
            )
        ),
    }
    output = {
        "date": "2026-10-27",
        "task": "paired order robustness",
        "data": str(Path(args.data)),
        "summary": summary,
        "records": records,
    }
    out = REPORTS / f"{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
