# -*- coding: utf-8 -*-
"""Generic 2x2 analysis for a supplementary study raw jsonl (A=draft+opt, B=draft,
C=opt, D=neither)."""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from scipy.stats import binomtest, ttest_1samp

SEED = 2026103104
A, B, C, D = "DRAFT_OPT_32", "DRAFT_NOOPT_32", "EMPTY_OPT_32", "EMPTY_NOOPT_32"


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


def test(x, y, name):
    n10 = sum(a == 1 and b == 0 for a, b in zip(x, y))
    n01 = sum(a == 0 and b == 1 for a, b in zip(x, y))
    p = float(binomtest(n10, n10 + n01, 0.5).pvalue) if n10 + n01 else 1.0
    diffs = [a - b for a, b in zip(x, y)]
    return {"comparison": name, "n": len(x), "n10": n10, "n01": n01,
            "diff_pp": round(sum(diffs) / len(diffs) * 100, 2), "ci95_pp": list(bci(diffs)), "p": p}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rows = rj(Path(args.raw))
    byq = defaultdict(dict)
    for r in rows:
        byq[r["question_id"]][r["condition"]] = int(bool(r["correct"]))
    qids = sorted(q for q in byq if all(c in byq[q] for c in (A, B, C, D)))
    if not qids:
        raise SystemExit("no complete 2x2 questions")
    vec = {c: [byq[q][c] for q in qids] for c in (A, B, C, D)}
    acc = {c: {"correct": sum(vec[c]), "n": len(vec[c]), "accuracy_pct": round(sum(vec[c]) / len(vec[c]) * 100, 2)}
           for c in (A, B, C, D)}
    tests = [test(vec[A], vec[C], "draft A-C"), test(vec[A], vec[B], "candidate A-B")]
    inter = [(vec[A][i] - vec[B][i]) - (vec[C][i] - vec[D][i]) for i in range(len(qids))]
    out = {"n": len(qids), "conditions": acc, "tests": tests,
           "interaction": {"interaction_pp": round(sum(inter) / len(inter) * 100, 2),
                           "ci95_pp": list(bci(inter)),
                           "p": float(ttest_1samp(inter, 0).pvalue) if len(set(inter)) > 1 else 1.0}}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
