from __future__ import annotations

import argparse
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
QUESTIONS = (
    ROOT / "data" / "independent" / "olympiadbench" / "ACTIVE_100_NUMERIC.jsonl"
)
KEYFILE = WORKSPACE / "key.rtf"
OUT_JSONL = ROOT / "reports" / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK.jsonl"
OUT_JSON = ROOT / "reports" / "OLYMPIADBENCH_ACTIVE_100_DEEPSEEK.json"
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
SAMPLES = 4
MAX_TOKENS = 512


SYSTEM_PROMPT = (
    "You are a rigorous mathematical solver. Solve the problem from scratch. "
    "Do not assume that answer choices exist. Show at most 8 concise steps, "
    "check the key constraints, and avoid unsupported claims. End with exactly "
    "one line of the form `Final answer: \\boxed{...}`. Put nothing after it. "
    "If the problem cannot be solved, use `Final answer: \\boxed{UNDETERMINED}`."
)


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


def call_api(key: str, question: str, sample_index: int) -> dict:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        "temperature": 0.7,
        "max_tokens": MAX_TOKENS,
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
                URL, headers=headers, json=payload, timeout=180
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
                "sample_index": sample_index,
                "content": content,
                "model": body.get("model"),
                "finish_reason": choice.get("finish_reason"),
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
                "latency": round(latency, 4),
                "attempts": attempt + 1,
            }
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(min(30, 2 ** attempt + 1))
    return {
        "ok": False,
        "sample_index": sample_index,
        "content": "",
        "model": None,
        "finish_reason": None,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "latency": 0.0,
        "attempts": 6,
        "error": last_error,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    rows = read_jsonl(QUESTIONS)
    if args.limit:
        rows = rows[: args.limit]

    done = {}
    if OUT_JSONL.exists():
        done = {record["id"]: record for record in read_jsonl(OUT_JSONL)}
    pending = [row for row in rows if row["id"] not in done]
    if not pending:
        print(json.dumps({"status": "already_complete", "count": len(done)}))
        return

    key = read_key()
    jobs = []
    results_by_question = defaultdict(dict)
    for row in pending:
        for sample_index in range(SAMPLES):
            jobs.append((row, sample_index))

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(call_api, key, row["question"], sample_index): (
                row["id"],
                sample_index,
            )
            for row, sample_index in jobs
        }
        completed = 0
        for future in as_completed(futures):
            question_id, sample_index = futures[future]
            results_by_question[question_id][sample_index] = future.result()
            completed += 1
            if completed % 40 == 0 or completed == len(jobs):
                print(
                    json.dumps(
                        {
                            "calls_done": completed,
                            "calls_total": len(jobs),
                            "elapsed_s": round(time.perf_counter() - started, 1),
                        }
                    ),
                    flush=True,
                )

    output = OUT_JSONL.open("a", encoding="utf-8")
    for row in pending:
        samples = [
            results_by_question[row["id"]][index] for index in range(SAMPLES)
        ]
        record = {
            "id": row["id"],
            "source_id": row["source_id"],
            "subject": row["subject"],
            "question": row["question"],
            "gold_answers": row["final_answers"],
            "samples": samples,
            "input_tokens": sum(sample["prompt_tokens"] for sample in samples),
            "generated_tokens": sum(
                sample["completion_tokens"] for sample in samples
            ),
            "total_tokens": sum(sample["total_tokens"] for sample in samples),
            "seconds": round(sum(sample["latency"] for sample in samples), 4),
            "ok": all(sample["ok"] for sample in samples),
        }
        output.write(json.dumps(record, ensure_ascii=False) + "\n")
        output.flush()
    output.close()

    records = {
        record["id"]: record for record in read_jsonl(OUT_JSONL)
    }
    ordered = [records[row["id"]] for row in rows if row["id"] in records]
    summary = {
        "task": "DeepSeek open-answer active solve, four independent samples",
        "requested_model": MODEL,
        "actual_models": sorted(
            {
                sample["model"]
                for record in ordered
                for sample in record["samples"]
                if sample["model"]
            }
        ),
        "count": len(ordered),
        "samples_per_question": SAMPLES,
        "max_tokens": MAX_TOKENS,
        "input_tokens": sum(record["input_tokens"] for record in ordered),
        "generated_tokens": sum(record["generated_tokens"] for record in ordered),
        "total_tokens": sum(record["total_tokens"] for record in ordered),
        "api_latency_sum_seconds": round(
            sum(record["seconds"] for record in ordered), 3
        ),
        "wall_seconds": round(time.perf_counter() - started, 3),
        "workers": 8,
        "records": ordered,
    }
    OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "count": summary["count"],
                "actual_models": summary["actual_models"],
                "input_tokens": summary["input_tokens"],
                "generated_tokens": summary["generated_tokens"],
                "wall_seconds": summary["wall_seconds"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
