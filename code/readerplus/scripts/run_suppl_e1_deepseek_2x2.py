# -*- coding: utf-8 -*-
"""E1: replicate the 198-problem draft x candidate 2x2 on DeepSeek as a second model."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
OUT = ROOT / "study_supplementary" / "e1"
KEYFILE = ROOT.parent / "key.rtf"
URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
CONDITIONS = [("DRAFT_OPT_32", "draft", True), ("DRAFT_NOOPT_32", "draft", False),
              ("EMPTY_OPT_32", "empty", True), ("EMPTY_NOOPT_32", "empty", False)]


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def read_key():
    m = re.search(r"sk-[A-Za-z0-9]{32}", KEYFILE.read_text(encoding="utf-8", errors="replace"))
    if not m:
        raise SystemExit("DeepSeek key not found")
    return m.group(0)


def call(key, system, user):
    payload = {"model": MODEL, "messages": [{"role": "system", "content": system},
               {"role": "user", "content": user}], "temperature": 0, "max_tokens": 32, "stream": False}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    last = None
    for attempt in range(5):
        try:
            started = time.perf_counter()
            resp = requests.post(URL, headers=headers, json=payload, timeout=120)
            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                last = f"HTTP {resp.status_code}"
                time.sleep(min(20, 2 ** attempt))
                continue
            resp.raise_for_status()
            body = resp.json()
            ch = body["choices"][0]
            return {"ok": True, "content": (ch.get("message") or {}).get("content") or "",
                    "finish_reason": ch.get("finish_reason"), "model": body.get("model"),
                    "prompt_tokens": int((body.get("usage") or {}).get("prompt_tokens") or 0),
                    "completion_tokens": int((body.get("usage") or {}).get("completion_tokens") or 0),
                    "seconds": round(time.perf_counter() - started, 4)}
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(min(20, 2 ** attempt))
    return {"ok": False, "content": "", "finish_reason": None, "model": None,
            "prompt_tokens": 0, "completion_tokens": 0, "seconds": 0.0, "error": last}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    from recovery_v2_scoring import score_final_answer
    base = ROOT / "study_recovery_confirm_v1"
    questions = {r["question_id"]: r for r in rj(base / "development" / "questions.jsonl")}
    candidates = {r["question_id"]: r for r in rj(base / "development" / "candidates.jsonl")}
    drafts = {r["question_id"]: r["raw_generated_text"] for r in rj(base / "development" / "initial_runs.jsonl")}
    primary = [q for q, r in questions.items() if r["draft_class"] == "intermediate_only_truncated"]
    system = (base / "prompts" / "system.txt").read_text(encoding="utf-8")
    template = (base / "prompts" / "completion.txt").read_text(encoding="utf-8")
    key = read_key()
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    raw = OUT / "raw" / "e1_runs.jsonl"
    done = {(r["question_id"], r["condition"]) for r in rj(raw)} if raw.exists() else set()
    jobs = []
    for qid in sorted(primary):
        for cid, mat, opt in CONDITIONS:
            if (qid, cid) in done:
                continue
            material = drafts[qid] if mat == "draft" else ""
            options = "\n".join(f"{i+1}. {c}" for i, c in enumerate(candidates[qid]["candidates"])) if opt else ""
            user = (template.replace("{question_text}", questions[qid]["question_text"])
                    .replace("{material_text}", material).replace("{options_text}", options))
            jobs.append((qid, cid, user))
    if args.limit:
        jobs = jobs[:args.limit]
    print(json.dumps({"pending": len(jobs), "already": len(done), "model": MODEL}, ensure_ascii=False), flush=True)
    started = time.perf_counter()
    with raw.open("a", encoding="utf-8") as sink, ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(call, key, system, user): (qid, cid) for qid, cid, user in jobs}
        for i, fut in enumerate(as_completed(futures), 1):
            qid, cid = futures[fut]
            res = fut.result()
            sc = score_final_answer(res["content"], questions[qid]["reference_answer"])
            rec = {"study": "suppl_e1", "question_id": qid, "subject": questions[qid]["subject"],
                   "condition": cid, "correct": sc["correct"], "submission_valid": sc["submission_valid"],
                   "parseable": sc["prediction"] is not None,
                   "prediction": sc["prediction"].latex if sc["prediction"] is not None else None,
                   **res}
            sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
            sink.flush()
            if i % 80 == 0 or i == len(jobs):
                print(json.dumps({"progress": i, "total": len(jobs),
                                  "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False), flush=True)
    print(json.dumps({"done": len(rj(raw)), "elapsed_s": round(time.perf_counter() - started, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout = __import__("io").TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
