# -*- coding: utf-8 -*-
"""E8: post-hoc non-inferiority of the trailing excerpt versus the full draft.

diff = trailing - full (percentage points). Non-inferiority at margin delta means
the lower 95% paired-bootstrap bound is above -delta.
"""
from __future__ import annotations

import io
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
OUT = ROOT / "study_supplementary" / "e8"
SEED = 2026103104


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def bci(vals, reps=10000):
    rng = random.Random(SEED)
    n = len(vals)
    means = []
    for _ in range(reps):
        s = [vals[rng.randrange(n)] for _ in range(n)]
        means.append(sum(s) / n)
    means.sort()
    return round(means[249] * 100, 2), round(means[9749] * 100, 2)


def main():
    rows = rj(ROOT / "study_retention_full_v1" / "raw" / "completion_runs.jsonl")
    byq = defaultdict(dict)
    for r in rows:
        byq[r["question_id"]][r["condition"]] = int(bool(r["correct"]))
    qids = sorted(byq)
    full = [byq[q]["OFULL_OPT_32"] for q in qids]
    tail = [byq[q]["OTAIL_OPT_32"] for q in qids]
    diffs = [t - f for t, f in zip(tail, full)]
    point = round(sum(diffs) / len(diffs) * 100, 2)
    lo, hi = bci(diffs)
    margins = {}
    for margin in (2, 3, 5, 6, 10):
        margins[f"{margin}pp"] = {"margin": -margin, "lower_bound": lo, "non_inferior": lo > -margin}
    out = {"n": len(qids), "full_correct": sum(full), "tail_correct": sum(tail),
           "diff_tail_minus_full_pp": point, "ci95_pp": [lo, hi],
           "note": "Post-hoc; positive point estimate means trailing is slightly better.",
           "non_inferiority_by_margin": margins}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e8_noninferior.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
