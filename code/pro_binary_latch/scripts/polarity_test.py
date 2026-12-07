# -*- coding: utf-8 -*-
"""Probe whether the Fold-X verification judgments suffer from a yes-bias by
re-asking scope nodes in inverted and factual forms."""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from pbl.judgment_client import evaluate_questions
from paper_thesis_judge_v2 import CONTEXT, MODEL, NODES, URL

SCOPE = {"G1_MULTI_MODEL", "G2_GENERAL_COHORT", "G3_OPEN_ENDED", "G4_BUDGET",
         "G7_SCORING", "G8_LANGUAGE", "G9_INITIAL_CAP"}


def key() -> str:
    text = Path(r"C:/Users/Admin/Downloads/api-key.txt").read_text(encoding="utf-8", errors="replace")
    return re.search(r"[A-Za-z0-9_-]{30,}", text).group(0)


def run(questions, label):
    data, sec = evaluate_questions(CONTEXT, questions, url=URL, api_key=key(), model=MODEL)
    results = {r["id"]: r for r in data["results"]}
    print(f"[{label}] elapsed={sec:.2f}s")
    for q in questions:
        r = results[q["id"]]
        p = float(r.get("yes_probability", r["probabilities"][1]))
        print(f"  {q['id']:22s} {'yes' if p >= 0.5 else 'no':3s} p_yes={p:.3f}")


def main():
    inverted = [
        {"id": n[0], "type": "binary",
         "question": f"Does the claim '{n[2]}' still need a supplementary experiment (that is, is it NOT yet established)?"}
        for n in NODES if n[0] in SCOPE
    ]
    run(inverted, "inverted-needs-experiment")
    factual = [
        {"id": "G1_MULTI_MODEL", "type": "binary",
         "question": "Was the experiment run on more than one model checkpoint?"},
        {"id": "G2_GENERAL_COHORT", "type": "binary",
         "question": "Was the experiment run on problems that already had a successful first answer?"},
        {"id": "G3_OPEN_ENDED", "type": "binary",
         "question": "Was the model asked to solve open-ended without candidate options?"},
        {"id": "G4_BUDGET", "type": "binary",
         "question": "Was the main recovery protocol run at a budget other than 32 tokens?"},
        {"id": "G7_SCORING", "type": "binary",
         "question": "Was a systematic mathematical-equivalence audit across notation variants performed?"},
        {"id": "G8_LANGUAGE", "type": "binary",
         "question": "Was the recovery prompt run in a language other than Chinese?"},
        {"id": "G9_INITIAL_CAP", "type": "binary",
         "question": "Was the initial draft generated with a cap other than 1,024 tokens?"},
    ]
    run(factual, "factual")


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
