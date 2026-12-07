from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study_recovery_mechanism_v1"
DEV = STUDY / "development"
CHECKS = STUDY / "checks"
KEYFILE = ROOT.parent / "key.rtf"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
URL = "https://api.deepseek.com/chat/completions"
API_MODEL = "deepseek-chat"
RAW_OUT = DEV / "variant_api_calls.jsonl"
OUT = DEV / "variants.jsonl"
VALIDATION = DEV / "variant_validation.csv"
RAW_LOCK = threading.Lock()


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


def call_api(
    key: str,
    system: str,
    user: str,
    max_tokens: int,
    json_mode: bool,
) -> dict:
    payload = {
        "model": API_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    last_error = None
    for attempt in range(6):
        try:
            started = time.perf_counter()
            response = requests.post(URL, headers=headers, json=payload, timeout=240)
            latency = time.perf_counter() - started
            if response.status_code == 429 or 500 <= response.status_code < 600:
                last_error = f"HTTP {response.status_code}: {response.text[:200]}"
                time.sleep(min(30, 2**attempt + 1))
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
                "total_tokens": int(usage.get("total_tokens") or 0),
                "latency": round(latency, 4),
                "attempts": attempt + 1,
            }
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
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
        "attempts": 6,
        "error": last_error,
    }


def extract_math_spans(text: str) -> list[str]:
    patterns = [
        r"\$\$(.*?)\$\$",
        r"\\\[(.*?)\\\]",
        r"\\\((.*?)\\\)",
        r"(?<!\$)\$(?!\$)(.*?)(?<!\$)\$(?!\$)",
    ]
    spans = []
    occupied = []
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.S):
            if any(not (match.end() <= start or match.start() >= end) for start, end in occupied):
                continue
            spans.append((match.start(), match.group(1)))
            occupied.append((match.start(), match.end()))
    return [re.sub(r"\s+", " ", span).strip() for _, span in sorted(spans)]


def outside_numbers(text: str) -> list[str]:
    stripped = re.sub(r"\$\$.*?\$\$|\\\[.*?\\\]|\\\(.*?\\\)|(?<!\$)\$(?!\$).*?(?<!\$)\$(?!\$)", " ", text, flags=re.S)
    return re.findall(r"(?<![A-Za-z_])\d+(?:\.\d+)?", stripped)


def paraphrase_prompts(question: str, draft: str) -> tuple[str, str]:
    system = (
        "You are a mathematical text editor. Rewrite the supplied DRAFT in different "
        "natural language while preserving every mathematical expression, number, "
        "variable, equation, condition and inference exactly. Keep the same step order. "
        "Do not add, remove or solve anything. Do not add a final answer. "
        "Return only the rewritten draft, without markdown fences or commentary."
    )
    user = f"QUESTION:\n{question}\n\nDRAFT:\n{draft}"
    return system, user


def mutation_prompts(question: str, draft: str, feedback: str = "") -> tuple[str, str]:
    system = (
        "You construct controlled mathematical counterfactuals. Identify exactly one key "
        "mathematical relation in the DRAFT that can be changed locally by changing an "
        "operator, sign, coefficient, exponent, or equality direction. The change must alter "
        "the mathematical meaning. Do not solve the problem and do not target a specific "
        "option. Return strict JSON with keys before, after, why_changes_math. "
        "The before string must be an exact unique substring copied from DRAFT; after must "
        "be the corresponding changed substring. Do not return the whole draft."
    )
    user = f"QUESTION:\n{question}\n\nDRAFT:\n{draft}"
    if feedback:
        user += f"\n\nPrevious attempt rejected: {feedback}\nReturn a corrected JSON object."
    return system, user


def validate_paraphrase(original: str, paraphrase: str, tokenizer) -> tuple[bool, dict, str]:
    original_math = extract_math_spans(original)
    paraphrase_math = extract_math_spans(paraphrase)
    original_numbers = outside_numbers(original)
    paraphrase_numbers = outside_numbers(paraphrase)
    original_tokens = len(tokenizer.encode(original, add_special_tokens=False))
    paraphrase_tokens = len(tokenizer.encode(paraphrase, add_special_tokens=False))
    ratio = paraphrase_tokens / original_tokens if original_tokens else 0.0
    details = {
        "original_math_spans": len(original_math),
        "paraphrase_math_spans": len(paraphrase_math),
        "math_spans_equal": original_math == paraphrase_math,
        "outside_numbers_equal": original_numbers == paraphrase_numbers,
        "length_ratio": round(ratio, 4),
        "no_final_answer": "final answer" not in paraphrase.lower(),
        "not_identical": paraphrase.strip() != original.strip(),
    }
    ok = all(
        [
            details["math_spans_equal"],
            details["outside_numbers_equal"],
            0.70 <= ratio <= 1.30,
            details["no_final_answer"],
            details["not_identical"],
        ]
    )
    reason = "" if ok else "mathematical spans/numbers changed, length out of range, final answer found, or unchanged"
    return ok, details, reason


def validate_mutation(
    original: str,
    before: str,
    after: str,
    why: str,
) -> tuple[bool, dict, str]:
    before_count = original.count(before) if before else 0
    mutated = original.replace(before, after, 1) if before_count == 1 else ""
    original_math = extract_math_spans(original)
    mutated_math = extract_math_spans(mutated) if mutated else []
    changed_positions = [
        index
        for index, (left, right) in enumerate(zip(original_math, mutated_math))
        if left != right
    ]
    same_math_length = len(original_math) == len(mutated_math)
    details = {
        "before_unique_count": before_count,
        "before_after_different": bool(before and after and before != after),
        "why_nonempty": bool(why.strip()),
        "same_math_span_count": same_math_length,
        "changed_math_positions": changed_positions,
        "no_final_answer": "final answer" not in mutated.lower(),
    }
    ok = all(
        [
            before_count == 1,
            details["before_after_different"],
            details["why_nonempty"],
            same_math_length,
            len(changed_positions) == 1,
            details["no_final_answer"],
        ]
    )
    reason = "" if ok else "replacement not unique, multiple/no math changes, or final answer found"
    return ok, details, reason


def generate_job(key: str, job: dict) -> dict:
    row = job["row"]
    kind = job["kind"]
    qid = row["question_id"]
    original = row["original_draft_excerpt"]
    feedback = ""
    for try_index in range(1, 4):
        if kind == "paraphrase":
            system, user = paraphrase_prompts(row["question_text"], original)
            response = call_api(key, system, user, 1800, False)
            content = response["content"].strip()
            ok, details, reason = validate_paraphrase(original, content, job["tokenizer"])
            parsed = None
        else:
            system, user = mutation_prompts(row["question_text"], original, feedback)
            response = call_api(key, system, user, 500, True)
            content = response["content"].strip()
            parsed = None
            details = {}
            reason = ""
            try:
                parsed = json.loads(content)
                before = str(parsed.get("before") or "")
                after = str(parsed.get("after") or "")
                why = str(parsed.get("why_changes_math") or "")
                ok, details, reason = validate_mutation(original, before, after, why)
            except Exception as exc:
                ok = False
                reason = f"invalid JSON: {type(exc).__name__}: {exc}"
        record = {
            "question_id": qid,
            "kind": kind,
            "try_index": try_index,
            **response,
            "parsed": parsed,
            "validation": details,
            "validation_pass": ok,
            "validation_reason": reason,
        }
        with RAW_LOCK:
            job["raw_sink"].write(json.dumps(record, ensure_ascii=False) + "\n")
            job["raw_sink"].flush()
        if ok:
            return record
        feedback = reason
    return record


def main() -> None:
    rows = read_jsonl(DEV / "mechanism_questions.jsonl")
    if len(rows) != 60:
        raise ValueError(f"expected 60 mechanism questions, got {len(rows)}")
    raw_done = read_jsonl(RAW_OUT)
    completed = {
        (row["question_id"], row["kind"])
        for row in read_jsonl(OUT)
    }
    pending = []
    for row in rows:
        for kind in ("paraphrase", "mutation"):
            if (row["question_id"], kind) not in completed:
                pending.append((row, kind))
    if not pending:
        print(json.dumps({"status": "already_complete"}))
        return

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    key = read_key()
    RAW_OUT.parent.mkdir(parents=True, exist_ok=True)
    with RAW_OUT.open("a", encoding="utf-8") as raw_sink:
        jobs = [
            {"row": row, "kind": kind, "tokenizer": tokenizer, "raw_sink": raw_sink}
            for row, kind in pending
        ]
        results = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(generate_job, key, job): job for job in jobs}
            for index, future in enumerate(as_completed(futures), 1):
                result = future.result()
                results.append(result)
                if index % 20 == 0 or index == len(futures):
                    print(
                        json.dumps(
                            {
                                "done": index,
                                "total": len(futures),
                                "passed": sum(r["validation_pass"] for r in results),
                            },
                            ensure_ascii=False,
                        ),
                        flush=True,
                    )

    by_q: dict[str, dict] = {}
    for row in read_jsonl(RAW_OUT):
        if not row["validation_pass"]:
            continue
        by_q.setdefault(row["question_id"], {})[row["kind"]] = row
    variants = []
    failures = []
    for row in rows:
        parts = by_q.get(row["question_id"], {})
        if not all(kind in parts for kind in ("paraphrase", "mutation")):
            failures.append(
                {
                    "question_id": row["question_id"],
                    "missing": [
                        kind for kind in ("paraphrase", "mutation") if kind not in parts
                    ],
                }
            )
            continue
        paraphrase = parts["paraphrase"]["content"].strip()
        mut = parts["mutation"]["parsed"]
        before = str(mut["before"])
        after = str(mut["after"])
        mutated = row["original_draft_excerpt"].replace(before, after, 1)
        variants.append(
            {
                "question_id": row["question_id"],
                "subject": row["subject"],
                "question_text": row["question_text"],
                "reference_answer": row["reference_answer"],
                "candidates": row["candidates"],
                "correct_position": row["correct_position"],
                "original": row["original_draft_excerpt"],
                "paraphrase": paraphrase,
                "mutated": mutated,
                "mutation_before": before,
                "mutation_after": after,
                "mutation_reason": mut["why_changes_math"],
                "paraphrase_validation": parts["paraphrase"]["validation"],
                "mutation_validation": parts["mutation"]["validation"],
            }
        )
    OUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in variants),
        encoding="utf-8",
    )
    with VALIDATION.open("w", newline="", encoding="utf-8") as handle:
        import csv

        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "question_id",
                "subject",
                "before",
                "after",
                "reason",
                "original_tokens",
                "paraphrase_tokens",
                "paraphrase_ratio",
            ],
        )
        writer.writeheader()
        for row in variants:
            writer.writerow(
                {
                    "question_id": row["question_id"],
                    "subject": row["subject"],
                    "before": row["mutation_before"],
                    "after": row["mutation_after"],
                    "reason": row["mutation_reason"],
                    "original_tokens": len(
                        tokenizer.encode(row["original"], add_special_tokens=False)
                    ),
                    "paraphrase_tokens": len(
                        tokenizer.encode(row["paraphrase"], add_special_tokens=False)
                    ),
                    "paraphrase_ratio": row["paraphrase_validation"]["length_ratio"],
                }
            )
    summary = {
        "requested_variants": 60,
        "complete_pairs": len(variants),
        "failed_pairs": len(failures),
        "failures": failures,
        "api_calls": len(raw_done) + len(pending) * 2,
        "total_prompt_tokens": sum(r["prompt_tokens"] for r in read_jsonl(RAW_OUT)),
        "total_completion_tokens": sum(
            r["completion_tokens"] for r in read_jsonl(RAW_OUT)
        ),
        "total_api_seconds": round(
            sum(r["latency"] for r in read_jsonl(RAW_OUT)), 3
        ),
    }
    (CHECKS / "variant_generation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
