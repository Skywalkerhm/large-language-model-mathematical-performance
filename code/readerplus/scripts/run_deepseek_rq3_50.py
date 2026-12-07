from __future__ import annotations

import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "paired_math_v2" / "rq3_leakage" / "RQ3_50.jsonl"
KEYFILE = ROOT.parent / "key.rtf"
OUT_JSONL = ROOT / "reports" / "DEEPSEEK_RQ3_50.jsonl"
OUT_JSON = ROOT / "reports" / "DEEPSEEK_RQ3_50.json"
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"


def read_key() -> str:
    raw = KEYFILE.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"sk-[A-Za-z0-9]{32}", raw)
    if not match:
        raise SystemExit("DeepSeek key not found")
    return match.group(0)


def parse_choice(text: str) -> int | None:
    match = re.search(r"Final answer:\s*([1-4])", text or "", re.I) or re.search(
        r"\b([1-4])\b", text or ""
    )
    return int(match.group(1)) - 1 if match else None


def call_api(key: str, system: str, user: str, max_tokens: int) -> dict:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    for attempt in range(6):
        try:
            st = time.perf_counter()
            resp = requests.post(URL, headers=headers, json=payload, timeout=120)
            latency = time.perf_counter() - st
            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                time.sleep(min(30, 2**attempt + 1))
                continue
            resp.raise_for_status()
            body = resp.json()
            choice = body["choices"][0]
            text = (choice.get("message") or {}).get("content") or ""
            usage = body.get("usage") or {}
            return {
                "ok": True,
                "content": text,
                "model": body.get("model"),
                "finish_reason": choice.get("finish_reason"),
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
                "latency": round(latency, 4),
            }
        except Exception as exc:  # noqa: BLE001
            time.sleep(min(30, 2**attempt + 1))
    return {
        "ok": False,
        "content": "",
        "model": None,
        "finish_reason": None,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "latency": 0.0,
    }


def open_prompt(question: str) -> tuple[str, str]:
    system = (
        "You are a rigorous mathematical solver. Solve the problem from scratch. "
        "Show concise steps and end with exactly one line `Final answer: \\boxed{...}`."
    )
    return system, question


def reason_prompt(question: str, candidates: list[str]) -> tuple[str, str]:
    lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
    user = (
        f"Problem: {question}\nOptions:\n{lines}\n"
        "Solve concisely using at most 4 steps. Do not repeat the options. "
        "Your final line must be exactly `Final answer: N` with N in 1-4."
    )
    return "You are a careful mathematical solver. Solve and choose one option.", user


def main() -> None:
    rows = [
        json.loads(x)
        for x in QUESTIONS.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    done = {}
    if OUT_JSONL.exists():
        for line in OUT_JSONL.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                    done[r["id"]] = r
                except Exception:
                    pass
    pending = [r for r in rows if r["id"] not in done]
    key = read_key()

    jobs = []
    for row in pending:
        jobs.append((row["id"], "A", *open_prompt(row["question"]), 1024))
        sys_a, user_a = reason_prompt(row["question"], row["candidates"])
        jobs.append((row["id"], "B_reason", sys_a, user_a, 1024))

    print(
        json.dumps(
            {"questions_total": len(rows), "done": len(done), "calls": len(jobs)},
            ensure_ascii=False,
        ),
        flush=True,
    )
    results: dict[str, dict] = {}
    for r in done.values():
        results.setdefault(r["id"], {})[r["kind"]] = r

    sink = OUT_JSONL.open("a", encoding="utf-8")
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(call_api, key, system, user, max_tokens): (qid, kind)
            for qid, kind, system, user, max_tokens in jobs
        }
        for fut in as_completed(futures):
            qid, kind = futures[fut]
            res = fut.result()
            res["id"] = qid
            res["kind"] = kind
            sink.write(json.dumps(res, ensure_ascii=False) + "\n")
            sink.flush()
    sink.close()

    # Reassemble
    all_results = {}
    for line in OUT_JSONL.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            all_results.setdefault(r["id"], {})[r["kind"]] = r

    from sympy import simplify  # noqa: F401

    # Use the readerplus open_math parser for A correctness.
    sys.path.insert(0, str(ROOT / "src"))
    from readerplus.open_math import answers_equivalent, parse_math_answer  # noqa: E402

    records = []
    for row in rows:
        parts = all_results.get(row["id"], {})
        a_res = parts.get("A", {})
        br_res = parts.get("B_reason", {})
        gold = parse_math_answer(f"Final answer: \\boxed{{{row['boxed_answer']}}}")
        a_pred = parse_math_answer(a_res.get("content", ""))
        a_correct = bool(
            gold is not None
            and a_pred is not None
            and answers_equivalent(a_pred, gold)
        )
        br_pred = parse_choice(br_res.get("content", ""))
        records.append(
            {
                "id": row["id"],
                "subject": row["subject"],
                "gold_index": row["gold_index"],
                "A": {"prediction": a_pred.latex if a_pred else None, "correct": a_correct,
                       **{k: v for k, v in a_res.items() if k != "id" and k != "kind"}},
                "B_reason": {"prediction": br_pred, "correct": br_pred == row["gold_index"],
                              **{k: v for k, v in br_res.items() if k != "id" and k != "kind"}},
            }
        )

    n = len(records)
    summary = {
        "count": n,
        "A_correct": sum(int(r["A"]["correct"]) for r in records),
        "A_accuracy": sum(int(r["A"]["correct"]) for r in records) / n,
        "B_reason_correct": sum(int(r["B_reason"]["correct"]) for r in records),
        "B_reason_accuracy": sum(int(r["B_reason"]["correct"]) for r in records) / n,
        "prompt_tokens": sum(
            int(r["A"].get("prompt_tokens") or 0) + int(r["B_reason"].get("prompt_tokens") or 0)
            for r in records
        ),
        "completion_tokens": sum(
            int(r["A"].get("completion_tokens") or 0) + int(r["B_reason"].get("completion_tokens") or 0)
            for r in records
        ),
    }
    OUT_JSON.write_text(
        json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("wrote", OUT_JSON)


if __name__ == "__main__":
    main()
