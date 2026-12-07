from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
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

from readerplus import ReaderV3  # noqa: E402


DATA = (
    ROOT
    / "data"
    / "independent"
    / "olympiadbench"
    / "study_v1"
    / "DEV40_CANDIDATES.jsonl"
)
REPORTS = ROOT / "reports"
KEYFILE = WORKSPACE / "key.rtf"
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
ORDERS = ((0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2))


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def read_key() -> str:
    raw = KEYFILE.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"sk-[A-Za-z0-9]{32}", raw)
    if not match:
        raise SystemExit("DeepSeek key not found")
    return match.group(0)


def parse_option(text: str, count: int) -> int | None:
    match = re.search(r"\b([1-9])\b", text or "")
    if not match:
        return None
    value = int(match.group(1)) - 1
    return value if 0 <= value < count else None


def option_lines(candidates: list[dict]) -> str:
    lines = []
    for index, candidate in enumerate(candidates, 1):
        if candidate.get("kind") == "none_of_above":
            lines.append(f"{index}. None of the above")
        else:
            lines.append(f"{index}. ${candidate['latex']}$")
    return "\n".join(lines)


def native_pick(native, question: str, candidates: list[dict], option_order) -> dict:
    ordered = [candidates[index] for index in option_order]
    prompt = (
        f"Problem: {question}\nOptions:\n{option_lines(ordered)}\n"
        f"Return only the option number (1-{len(ordered)}). Do not explain."
    )
    with native.lock:
        batch = native.tokenizer.apply_chat_template(
            [
                {
                    "role": "system",
                    "content": "You are a careful mathematical judge. Return only the option number.",
                },
                {"role": "user", "content": prompt},
            ],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            enable_thinking=False,
        )
        encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
        started = time.perf_counter()
        generated = native.model.generate(
            input_ids=encoded,
            max_new_tokens=8,
            do_sample=False,
            pad_token_id=native.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        seconds = time.perf_counter() - started
        output_ids = generated[0, encoded.shape[-1] :]
        text = native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    local = parse_option(text, len(ordered))
    original = option_order[local] if local is not None else None
    return {
        "raw": text,
        "local_index": local,
        "pred_index": original,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(seconds, 4),
    }


def deepseek_call(key: str, question: str, candidates: list[dict], option_order) -> dict:
    ordered = [candidates[index] for index in option_order]
    prompt = (
        f"Problem: {question}\nOptions:\n{option_lines(ordered)}\n"
        f"Return only the option number (1-{len(ordered)}). Do not explain."
    )
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": "You are a careful mathematical judge. Return only the option number.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_tokens": 8,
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
            text = (choice.get("message") or {}).get("content") or ""
            usage = body.get("usage") or {}
            local = parse_option(text, len(ordered))
            original = option_order[local] if local is not None else None
            return {
                "ok": True,
                "raw": text,
                "local_index": local,
                "pred_index": original,
                "model": body.get("model"),
                "input_tokens": int(usage.get("prompt_tokens") or 0),
                "generated_tokens": int(usage.get("completion_tokens") or 0),
                "seconds": round(latency, 4),
                "attempts": attempt + 1,
            }
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(min(30, 2 ** attempt + 1))
    return {
        "ok": False,
        "raw": "",
        "local_index": None,
        "pred_index": None,
        "model": None,
        "input_tokens": 0,
        "generated_tokens": 0,
        "seconds": 0.0,
        "attempts": 6,
        "error": last_error,
    }


def majority(votes: list[int | None], count: int) -> tuple[int | None, bool]:
    valid = [vote for vote in votes if vote is not None]
    if not valid:
        return None, False
    counts = Counter(valid)
    top = max(counts.values())
    winners = [index for index, value in counts.items() if value == top]
    if len(winners) != 1:
        return None, False
    return winners[0], True


def evaluate_question(
    arm: str,
    row: dict,
    condition: str,
    native=None,
    reader=None,
    key: str | None = None,
) -> dict:
    condition_data = row["conditions"][condition]
    candidates = condition_data["candidates"]
    if condition == "no_answer":
        option_orders = [
            tuple(list(order) + [4])
            for order in ORDERS
        ]
        correct_index = condition_data["correct_choice_index"]
    else:
        option_orders = list(ORDERS)
        correct_index = condition_data["gold_index"]

    if arm == "reader":
        if condition == "no_answer":
            return {
                "id": row["id"],
                "condition": condition,
                "arm": arm,
                "supported": False,
                "reason": "ReaderV3 is fixed to four candidate slots",
            }
        started = time.perf_counter()
        decision = reader.score(row["question"], [item["latex"] for item in candidates])
        return {
            "id": row["id"],
            "condition": condition,
            "arm": arm,
            "supported": True,
            "pred_index": decision.answer_index,
            "correct": decision.answer_index == correct_index,
            "resolved": True,
            "probabilities": decision.probabilities,
            "confidence": decision.confidence,
            "margin": decision.margin,
            "seconds": round(time.perf_counter() - started, 4),
            "input_tokens": None,
            "generated_tokens": 0,
            "token_measurement": "not_exposed_by_ReaderV3_score",
        }

    order_results = []
    if arm == "native":
        for order in option_orders:
            order_results.append(
                native_pick(native, row["question"], candidates, order)
            )
    elif arm == "deepseek":
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(deepseek_call, key, row["question"], candidates, order)
                for order in option_orders
            ]
            order_results = [future.result() for future in futures]
    else:
        raise ValueError(f"unknown arm {arm}")

    votes = [result["pred_index"] for result in order_results]
    prediction, resolved = majority(votes, len(candidates))
    return {
        "id": row["id"],
        "condition": condition,
        "arm": arm,
        "supported": True,
        "pred_index": prediction,
        "correct": prediction == correct_index if prediction is not None else False,
        "resolved": resolved,
        "votes": votes,
        "orders": order_results,
        "input_tokens": sum(result["input_tokens"] for result in order_results),
        "generated_tokens": sum(result["generated_tokens"] for result in order_results),
        "seconds": round(sum(result["seconds"] for result in order_results), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--arms", default="native,reader,deepseek")
    parser.add_argument("--conditions", default="standard,adversarial,no_answer")
    parser.add_argument("--tag", default="SMOKE")
    args = parser.parse_args()
    rows = read_jsonl(DATA)[: args.limit]
    arms = [value.strip() for value in args.arms.split(",") if value.strip()]
    conditions = [
        value.strip() for value in args.conditions.split(",") if value.strip()
    ]

    native = reader = None
    if "native" in arms or "reader" in arms:
        from demo.native_qwen import NATIVE

        NATIVE.load()
        native = NATIVE
    if "reader" in arms:
        reader = ReaderV3()
    key = read_key() if "deepseek" in arms else None

    records = []
    started = time.perf_counter()
    for arm in arms:
        for condition in conditions:
            for row in rows:
                record = evaluate_question(
                    arm,
                    row,
                    condition,
                    native=native,
                    reader=reader,
                    key=key,
                )
                records.append(record)
                print(
                    json.dumps(
                        {
                            "arm": arm,
                            "condition": condition,
                            "id": row["id"],
                            "correct": record.get("correct"),
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
    elapsed = time.perf_counter() - started

    summary = {}
    for arm in arms:
        summary[arm] = {}
        for condition in conditions:
            subset = [
                record
                for record in records
                if record["arm"] == arm and record["condition"] == condition
            ]
            supported = [record for record in subset if record.get("supported")]
            summary[arm][condition] = {
                "count": len(subset),
                "supported": len(supported),
                "correct": sum(int(record.get("correct", False)) for record in supported),
                "accuracy": (
                    sum(int(record.get("correct", False)) for record in supported)
                    / len(supported)
                    if supported
                    else None
                ),
                "resolved": sum(int(record.get("resolved", False)) for record in supported),
                "input_tokens": sum(
                    (record.get("input_tokens") or 0) for record in supported
                ),
                "generated_tokens": sum(
                    record.get("generated_tokens", 0) for record in supported
                ),
                "seconds": round(
                    sum(record.get("seconds", 0.0) for record in supported), 3
                ),
            }
    output = {
        "date": "2026-10-27",
        "task": "ReaderPlus study smoke test",
        "count": len(rows),
        "conditions": conditions,
        "arms": arms,
        "elapsed_seconds": round(elapsed, 3),
        "summary": summary,
        "records": records,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"READERPLUS_STUDY_V1_{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
