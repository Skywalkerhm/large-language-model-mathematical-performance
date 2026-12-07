from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "mechanism_audit_v2"
ANALYSIS = AUDIT / "analysis"
RAW = AUDIT / "raw" / "error_target_reviews.jsonl"
KEYFILE = ROOT.parent / "key.rtf"
MECH = ROOT / "study_recovery_mechanism_v1" / "development" / "variants.jsonl"
URL = "https://api.deepseek.com/chat/completions"
REVIEWERS = [
    ("reviewer_1_chat", "deepseek-chat"),
    ("reviewer_2_chat", "deepseek-chat"),
]


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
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


def extract_json(text: str) -> dict | None:
    candidates = re.findall(r"\{.*?\}", text, flags=re.S)
    for candidate in reversed(candidates):
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except Exception:
            continue
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def call_reviewer(
    key: str,
    reviewer_id: str,
    model: str,
    question: str,
    original: str,
    before: str,
    after: str,
) -> dict:
    if reviewer_id == "reviewer_2_chat":
        system = (
            "Independently audit a controlled mathematical mutation. You cannot see any "
            "candidate model output. First verify whether the before relation is valid and "
            "the after relation is invalid. Then check whether the invalid relation forces "
            "one specific different final answer. Use null when the altered branch is not "
            "sufficient to determine a unique final value. Do not use knowledge of any model "
            "answer. Return only one JSON object with keys error_is_real, "
            "specific_wrong_target, derivation, confidence."
        )
    else:
        system = (
            "You are a blinded mathematical reviewer. You do not see any model output. "
            "Assess only the QUESTION, ORIGINAL DRAFT and the single LOCAL MUTATION. "
            "Determine whether the altered relation is mathematically erroneous and whether "
            "it is sufficient to force a specific different final answer. If a specific wrong "
            "target follows, give that target; otherwise use null. Do not infer targets from "
            "observed answers. Return strict JSON with keys: error_is_real (boolean), "
            "specific_wrong_target (string or null), derivation (string), confidence (0-1)."
        )
    user = (
        f"QUESTION:\n{question}\n\n"
        f"ORIGINAL DRAFT:\n{original}\n\n"
        f"LOCAL MUTATION BEFORE:\n{before}\n\n"
        f"LOCAL MUTATION AFTER:\n{after}"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "max_tokens": 900,
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    error = None
    for attempt in range(6):
        try:
            started = time.perf_counter()
            response = requests.post(URL, headers=headers, json=payload, timeout=240)
            latency = time.perf_counter() - started
            if response.status_code == 429 or 500 <= response.status_code < 600:
                error = f"HTTP {response.status_code}: {response.text[:160]}"
                time.sleep(min(30, 2**attempt + 1))
                continue
            response.raise_for_status()
            body = response.json()
            content = (body["choices"][0].get("message") or {}).get("content") or ""
            usage = body.get("usage") or {}
            parsed = extract_json(content)
            return {
                "ok": parsed is not None,
                "content": content,
                "parsed": parsed,
                "model": body.get("model"),
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "latency": round(latency, 4),
                "attempts": attempt + 1,
                "error": None if parsed is not None else "invalid JSON",
            }
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            time.sleep(min(30, 2**attempt + 1))
    return {
        "ok": False,
        "content": "",
        "parsed": None,
        "model": None,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "latency": 0.0,
        "attempts": 6,
        "error": error,
    }


def main() -> None:
    rows = read_jsonl(MECH)
    done = {
        (row["question_id"], row["reviewer_id"])
        for row in read_jsonl(RAW)
    }
    jobs = []
    for row in rows:
        for reviewer_id, model in REVIEWERS:
            if (row["question_id"], reviewer_id) not in done:
                jobs.append((row, reviewer_id, model))
    if not jobs:
        print(json.dumps({"status": "already_complete"}))
        return
    key = read_key()
    RAW.parent.mkdir(parents=True, exist_ok=True)
    import threading

    lock = threading.Lock()
    completed = 0
    with RAW.open("a", encoding="utf-8") as sink:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {
                pool.submit(
                    call_reviewer,
                    key,
                    reviewer_id,
                    model,
                    row["question_text"],
                    row["original"],
                    row["mutation_before"],
                    row["mutation_after"],
                ): (row, reviewer_id)
                for row, reviewer_id, model in jobs
            }
            for future in as_completed(futures):
                row, reviewer_id = futures[future]
                result = future.result()
                record = {
                    "question_id": row["question_id"],
                    "reviewer_id": reviewer_id,
                    **result,
                }
                with lock:
                    sink.write(json.dumps(record, ensure_ascii=False) + "\n")
                    sink.flush()
                completed += 1
                if completed % 20 == 0 or completed == len(futures):
                    print(
                        json.dumps(
                            {"done": completed, "total": len(futures)},
                            ensure_ascii=False,
                        ),
                        flush=True,
                    )

    records = read_jsonl(RAW)
    latest = {}
    for row in records:
        latest[(row["question_id"], row["reviewer_id"])] = row
    output = []
    for row in rows:
        r1 = latest.get((row["question_id"], "reviewer_1_chat"), {})
        r2 = latest.get((row["question_id"], "reviewer_2_chat"), {})
        p1 = (r1.get("parsed") or {})
        p2 = (r2.get("parsed") or {})
        t1 = p1.get("specific_wrong_target")
        t2 = p2.get("specific_wrong_target")
        n1 = re.sub(r"\s+", "", str(t1)).lower() if t1 else ""
        n2 = re.sub(r"\s+", "", str(t2)).lower() if t2 else ""
        output.append(
            {
                "question_id": row["question_id"],
                "reviewer_1_ok": bool(r1.get("ok")),
                "reviewer_2_ok": bool(r2.get("ok")),
                "reviewer_1_target": t1,
                "reviewer_2_target": t2,
                "reviewer_1_confidence": p1.get("confidence"),
                "reviewer_2_confidence": p2.get("confidence"),
                "agreement": (
                    "both_no_target"
                    if not t1 and not t2
                    else "same_target"
                    if n1 and n1 == n2
                    else "disagreement_or_uncertain"
                ),
                "adjudicated_target": (
                    t1 if n1 and n1 == n2 else None
                ),
                "adjudication_status": (
                    "automatic_agreement"
                    if (not t1 and not t2) or (n1 and n1 == n2)
                    else "pending_manual"
                ),
            }
        )
    import csv

    with (ANALYSIS / "error_targets_blinded.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output[0].keys()))
        writer.writeheader()
        writer.writerows(output)
    summary = {
        "questions": len(output),
        "both_no_target": sum(row["agreement"] == "both_no_target" for row in output),
        "same_target": sum(row["agreement"] == "same_target" for row in output),
        "pending_manual": sum(
            row["adjudication_status"] == "pending_manual" for row in output
        ),
    }
    (AUDIT / "checks" / "error_target_review_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
