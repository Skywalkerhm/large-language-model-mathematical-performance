# -*- coding: utf-8 -*-
"""E3: locate where the answer-bearing content of each draft sits (head vs tail).

For each of the 198 problems, test whether the gold answer (normalized string or
numeric value) appears in the leading excerpt, the trailing excerpt, or neither.
"""
from __future__ import annotations

import io
import json
import re
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
OUT = ROOT / "study_supplementary" / "e3"


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def norm(s: str) -> str:
    s = s.lower()
    for token in ("$", "\\left", "\\right", "\\,", "\\!", "\\;", "\\ ", "\\boxed{", "\\text", "\\\\"):
        s = s.replace(token, "")
    return re.sub(r"\s+", "", s)


def numbers(s: str):
    out = []
    for m in re.findall(r"-?\d+(?:\.\d+)?", s):
        try:
            out.append(float(m))
        except ValueError:
            pass
    for m in re.findall(r"\\frac\{(-?\d+(?:\.\d+)?)\}\{(-?\d+(?:\.\d+)?)\}", s):
        try:
            out.append(float(m[0]) / float(m[1]))
        except (ValueError, ZeroDivisionError):
            pass
    return out


def appears(gold: str, text: str) -> bool:
    ng = norm(gold)
    if ng and ng in norm(text):
        return True
    gnum = numbers(gold)
    if len(gnum) == 1:
        target = gnum[0]
        return any(abs(v - target) < 1e-9 for v in numbers(text))
    return False


def main():
    mats = rj(ROOT / "study_retention_full_v1" / "materials" / "retention_materials.jsonl")
    rows = []
    tally = Counter()
    for m in mats:
        gold = m["reference_answer"]
        head = appears(gold, m["o600"])
        tail = appears(gold, m["otail"])
        full = appears(gold, m["ofull"])
        if head and tail:
            key = "both"
        elif head:
            key = "head_only"
        elif tail:
            key = "tail_only"
        elif full:
            key = "full_only"  # present in full but not in either excerpt (e.g. in the middle)
        else:
            key = "neither"
        tally[key] += 1
        rows.append({"question_id": m["question_id"], "subject": m["subject"], "gold": gold,
                     "head": head, "tail": tail, "full": full, "bucket": key})
    out = {"n": len(rows), "buckets": dict(tally),
           "answer_bearing_position": {
               "in_head": tally["head_only"] + tally["both"],
               "in_tail": tally["tail_only"] + tally["both"],
               "neither": tally["neither"]},
           "rows": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e3_localization.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n", "buckets", "answer_bearing_position")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
