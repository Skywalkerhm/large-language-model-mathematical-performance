# -*- coding: utf-8 -*-
"""Pairwise paired analysis (exact McNemar + bootstrap CI) for a supplementary raw file."""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from scipy.stats import binomtest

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
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--filter-key", default="")
    ap.add_argument("--filter-value", default="")
    args = ap.parse_args()
    rows = rj(Path(args.raw))
    if args.filter_key:
        fv = int(args.filter_value) if args.filter_value.isdigit() else args.filter_value
        rows = [r for r in rows if r.get(args.filter_key) == fv]
    byq = defaultdict(dict)
    for r in rows:
        byq[r["question_id"]][r["condition"]] = int(bool(r["correct"]))
    qids = sorted(q for q in byq if args.a in byq[q] and args.b in byq[q])
    x = [byq[q][args.a] for q in qids]
    y = [byq[q][args.b] for q in qids]
    n10 = sum(a == 1 and b == 0 for a, b in zip(x, y))
    n01 = sum(a == 0 and b == 1 for a, b in zip(x, y))
    p = float(binomtest(n10, n10 + n01, 0.5).pvalue) if n10 + n01 else 1.0
    diffs = [a - b for a, b in zip(x, y)]
    out = {"n": len(qids), "a": args.a, "b": args.b,
           "a_correct": sum(x), "b_correct": sum(y),
           "diff_pp": round(sum(diffs) / len(diffs) * 100, 2), "ci95_pp": list(bci(diffs)),
           "n10": n10, "n01": n01, "p": p}
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
