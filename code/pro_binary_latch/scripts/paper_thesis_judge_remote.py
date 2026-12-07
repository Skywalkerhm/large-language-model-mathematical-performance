# -*- coding: utf-8 -*-
"""Re-run the paper-thesis judgment on the remote Fold-X Flash-1.3 SystemOne API
and save the result next to the local-4B judgment for comparison."""
from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path

from pbl.judgment_client import evaluate_questions
from paper_thesis_judge import CONTEXT, SUFFICIENCY_QUESTIONS, VERIFY_QUESTIONS

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
URL = os.environ.get("FOLDX_URL", "https://121.41.214.107:8890/v1/systemone")
MODEL = os.environ.get("FOLDX_MODEL", "Fold-X Flash-1.3")


def read_key() -> str:
    key = os.environ.get("FOLDX_API_KEY", "").strip()
    if key:
        return key
    keyfile = Path(os.environ.get("FOLDX_KEYFILE", r"C:/Users/Admin/Downloads/api-key.txt"))
    text = keyfile.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"[A-Za-z0-9_-]{30,}", text)
    if not match:
        raise SystemExit("no API key found in " + str(keyfile))
    return match.group(0)


def _run(questions: list[dict], label: str, key: str) -> list[dict]:
    data, elapsed = evaluate_questions(
        CONTEXT, questions, url=URL, api_key=key, model=MODEL, review_mode="standard")
    results = {item["id"]: item for item in data.get("results", [])}
    rows = []
    for q in questions:
        r = results[q["id"]]
        probs = [float(v) for v in r.get("probabilities", [])]
        yes = float(r.get("yes_probability", probs[1] if len(probs) > 1 else 0.5))
        conf = max(yes, 1.0 - yes)
        margin = abs(2.0 * yes - 1.0)
        rows.append({
            "id": q["id"], "question": q["question"],
            "choice": "yes" if yes >= 0.5 else "no",
            "p_yes": round(yes, 4), "confidence": round(conf, 4), "margin": round(margin, 4),
            "state": "accept" if conf >= 0.65 and margin >= 0.12 else "verify",
        })
    print(f"[{label}] elapsed={elapsed:.2f}s")
    for row in rows:
        print(f"  {row['id']:16s} {row['choice']:3s} p_yes={row['p_yes']:.3f} "
              f"margin={row['margin']:.3f} [{row['state']}]")
    return rows


def main() -> None:
    key = read_key()
    sufficiency = _run(SUFFICIENCY_QUESTIONS, "sufficiency-remote", key)
    verification = _run(VERIFY_QUESTIONS, "verification-remote", key)
    out = {
        "study": "paper_thesis_v1_remote",
        "judge": {"url": URL, "model": MODEL},
        "context": CONTEXT,
        "sufficiency": sufficiency,
        "verification": verification,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "paper_thesis_judgment_remote.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nsaved:", REPORTS / "paper_thesis_judgment_remote.json")


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
