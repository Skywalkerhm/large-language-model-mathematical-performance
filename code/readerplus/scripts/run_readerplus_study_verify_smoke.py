from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import torch


os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(SEMSTATE))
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


def build_prompt(question: str, candidate: dict) -> str:
    return (
        f"Problem:\n{question}\n\n"
        f"Candidate final answer: ${candidate['latex']}$\n\n"
        "Determine whether the candidate is mathematically correct. "
        "Return exactly one line:\n"
        "Verdict: CORRECT\n"
        "Verdict: INCORRECT\n"
        "or\n"
        "Verdict: UNDETERMINED"
    )


def parse_verdict(text: str) -> str | None:
    try:
        payload = json.loads(text)
        value = str(payload.get("verdict", "")).upper()
        if value in {"CORRECT", "INCORRECT", "UNDETERMINED"}:
            return value
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    match = re.search(r"Verdict:\s*(CORRECT|INCORRECT|UNDETERMINED)", text or "", re.I)
    return match.group(1).upper() if match else None


def native_verify(native, question: str, candidate: dict) -> dict:
    prompt = build_prompt(question, candidate)
    with native.lock:
        batch = native.tokenizer.apply_chat_template(
            [
                {
                    "role": "system",
                    "content": "You are a careful mathematical verifier. Do not guess.",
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
            max_new_tokens=16,
            do_sample=False,
            pad_token_id=native.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        seconds = time.perf_counter() - started
        output_ids = generated[0, encoded.shape[-1] :]
        text = native.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    return {
        "ok": True,
        "raw": text,
        "verdict": parse_verdict(text),
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(seconds, 4),
    }


def deepseek_verify(key: str, question: str, candidate: dict) -> dict:
    prompt = (
        f"Problem:\n{question}\n\n"
        f"Candidate final answer: ${candidate['latex']}$\n\n"
        "The candidate may use a different but mathematically equivalent form. "
        "Accept equivalent simplifications, factorizations, and formatting. "
        "Return only a JSON object with key `verdict` and value "
        "`CORRECT`, `INCORRECT`, or `UNDETERMINED`."
    )
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a careful mathematical verifier. Accept equivalent forms. "
                    "Return only valid JSON."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_tokens": 64,
        "response_format": {"type": "json_object"},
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
            return {
                "ok": True,
                "raw": text,
                "verdict": parse_verdict(text),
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
        "verdict": None,
        "model": None,
        "input_tokens": 0,
        "generated_tokens": 0,
        "seconds": 0.0,
        "attempts": 6,
        "error": last_error,
    }


def candidate_cases(row: dict) -> list[dict]:
    standard = row["conditions"]["standard"]
    adversarial = row["conditions"]["adversarial"]
    gold_index = standard["gold_index"]
    gold = standard["candidates"][gold_index]
    ordinary = next(
        item
        for index, item in enumerate(standard["candidates"])
        if index != gold_index
    )
    near = next(
        item
        for index, item in enumerate(adversarial["candidates"])
        if index != adversarial["gold_index"]
    )
    return [
        {"case": "gold", "expected": "CORRECT", "candidate": gold},
        {"case": "ordinary_wrong", "expected": "INCORRECT", "candidate": ordinary},
        {"case": "near_miss", "expected": "INCORRECT", "candidate": near},
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--arms", default="native,deepseek")
    parser.add_argument("--tag", default="VERIFY_SMOKE")
    args = parser.parse_args()
    rows = read_jsonl(DATA)[: args.limit]
    arms = [value.strip() for value in args.arms.split(",") if value.strip()]
    if "reader" in arms:
        raise SystemExit(
            "ReaderV3 has no binary single-candidate verifier; add a dedicated verifier head first."
        )
    native = None
    if "native" in arms:
        from demo.native_qwen import NATIVE

        NATIVE.load()
        native = NATIVE
    key = read_key() if "deepseek" in arms else None

    records = []
    for arm in arms:
        for row in rows:
            for case in candidate_cases(row):
                if arm == "native":
                    result = native_verify(native, row["question"], case["candidate"])
                else:
                    result = deepseek_verify(key, row["question"], case["candidate"])
                verdict = result.get("verdict")
                expected = case["expected"]
                records.append(
                    {
                        "id": row["id"],
                        "arm": arm,
                        "case": case["case"],
                        "expected": expected,
                        "candidate": case["candidate"],
                        **result,
                        "correct_judgment": verdict == expected,
                        "answered": verdict is not None,
                    }
                )
                print(
                    json.dumps(
                        {
                            "arm": arm,
                            "case": case["case"],
                            "id": row["id"],
                            "verdict": verdict,
                            "expected": expected,
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )

    summary = {}
    for arm in arms:
        subset = [record for record in records if record["arm"] == arm]
        by_case = {}
        for case in ("gold", "ordinary_wrong", "near_miss"):
            case_records = [record for record in subset if record["case"] == case]
            answered = [record for record in case_records if record["answered"]]
            by_case[case] = {
                "count": len(case_records),
                "answered": len(answered),
                "correct_judgment": sum(
                    int(record["correct_judgment"]) for record in answered
                ),
                "accuracy": (
                    sum(int(record["correct_judgment"]) for record in answered)
                    / len(answered)
                    if answered
                    else None
                ),
            }
        summary[arm] = by_case

    output = {
        "date": "2026-10-27",
        "task": "single-candidate verification smoke test",
        "count": len(rows),
        "arms": arms,
        "summary": summary,
        "records": records,
        "reader_note": "ReaderV3 has no binary verifier head and is not included.",
    }
    out = REPORTS / f"READERPLUS_STUDY_V1_{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
