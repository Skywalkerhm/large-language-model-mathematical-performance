# -*- coding: utf-8 -*-
"""E10: test whether the draft and candidate benefits overlap on individual problems.

Uses the existing 198-problem 2x2 (A=draft+opt, B=draft only, C=opt only, D=neither).
"""
from __future__ import annotations

import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
OUT = ROOT / "study_supplementary" / "e10"
A, B, C, D = "DRAFT_OPT_32", "DRAFT_NOOPT_32", "EMPTY_OPT_32", "EMPTY_NOOPT_32"


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    rows = rj(ROOT / "study_recovery_confirm_v1" / "development" / "primary_runs.jsonl")
    byq = defaultdict(dict)
    for r in rows:
        byq[r["question_id"]][r["condition_id"]] = int(bool(r["correct"]))
    qids = sorted(byq)
    counts = Counter()
    for q in qids:
        a, b, c, d = (byq[q].get(x, 0) for x in (A, B, C, D))
        if a == 1 and b == 0 and c == 0:
            counts["both_needed"] += 1
        elif a == 1 and b == 1 and c == 0:
            counts["draft_only_suffices"] += 1
        elif a == 1 and b == 0 and c == 1:
            counts["candidate_only_suffices"] += 1
        elif a == 1 and b == 1 and c == 1:
            counts["either_suffices"] += 1
        elif a == 0:
            counts["neither_recovers"] += 1
        else:
            counts["other"] += 1
    draft_helps = sum(1 for q in qids if byq[q].get(A) == 1 and byq[q].get(C) == 0)
    cand_helps = sum(1 for q in qids if byq[q].get(A) == 1 and byq[q].get(B) == 0)
    both_needed = counts["both_needed"]
    out = {
        "n": len(qids),
        "draft_marginal_helps": draft_helps,
        "candidate_marginal_helps": cand_helps,
        "both_needed": both_needed,
        "draft_only_suffices": counts["draft_only_suffices"],
        "candidate_only_suffices": counts["candidate_only_suffices"],
        "either_suffices": counts["either_suffices"],
        "neither_recovers": counts["neither_recovers"],
        "other": counts["other"],
        "overlap_of_marginal_help": {
            "intersection": both_needed,
            "union": draft_helps + cand_helps - both_needed,
            "jaccard": round(both_needed / (draft_helps + cand_helps - both_needed), 4)
            if draft_helps + cand_helps - both_needed else None,
            "independence_expected_intersection": round(draft_helps * cand_helps / len(qids), 2),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e10_overlap.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
