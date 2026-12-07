# -*- coding: utf-8 -*-
"""Analyze the full 198-problem retention design (OFULL/O600/OTAIL/EMPTY)."""
from __future__ import annotations

import io
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from scipy.stats import binomtest

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
STUDY = ROOT / "study_retention_full_v1"
OUT = STUDY / "tables"
SEED = 2026103104

COND = {
    "OFULL": "OFULL_OPT_32",
    "O600": "O600_OPT_32",
    "OTAIL": "OTAIL_OPT_32",
    "EMPTY": "EMPTY_OPT_32",
}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def bootstrap_ci(values: list[float], reps: int = 10000) -> list[float]:
    rng = random.Random(SEED)
    n = len(values)
    means = []
    for _ in range(reps):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    return [round(means[249] * 100, 2), round(means[9749] * 100, 2)]


def paired_test(x: list[int], y: list[int], name: str) -> dict:
    n10 = sum(a == 1 and b == 0 for a, b in zip(x, y))
    n01 = sum(a == 0 and b == 1 for a, b in zip(x, y))
    p = float(binomtest(n10, n10 + n01, 0.5).pvalue) if n10 + n01 else 1.0
    diffs = [a - b for a, b in zip(x, y)]
    return {
        "comparison": name,
        "n": len(x),
        "diff_pp": round(sum(diffs) / len(diffs) * 100, 2),
        "ci95_pp": bootstrap_ci(diffs),
        "n10": n10,
        "n01": n01,
        "p": p,
        "both_correct": sum(a == 1 and b == 1 for a, b in zip(x, y)),
        "both_wrong": sum(a == 0 and b == 0 for a, b in zip(x, y)),
    }


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvalues.items(), key=lambda kv: kv[1])
    adjusted = {}
    previous = 0.0
    for i, (key, p) in enumerate(ordered):
        value = min(1.0, (len(ordered) - i) * p)
        previous = max(previous, value)
        adjusted[key] = previous
    return adjusted


def main() -> None:
    rows = read_jsonl(STUDY / "raw" / "completion_runs.jsonl")
    materials = {r["question_id"]: r for r in read_jsonl(STUDY / "materials" / "retention_materials.jsonl")}
    byq: dict[str, dict[str, int]] = defaultdict(dict)
    for r in rows:
        byq[r["question_id"]][r["condition"]] = int(bool(r["correct"]))
    qids = sorted(byq)
    assert len(qids) == 198, len(qids)
    assert all(len(byq[q]) == 4 for q in qids), "missing conditions"

    vec = {key: [byq[q][cond] for q in qids] for key, cond in COND.items()}
    conditions = {
        key: {
            "correct": sum(vec[key]),
            "n": len(vec[key]),
            "accuracy_pct": round(sum(vec[key]) / len(vec[key]) * 100, 2),
        }
        for key in COND
    }

    specs = [
        ("full-lead", "OFULL", "O600"),
        ("full-tail", "OFULL", "OTAIL"),
        ("tail-lead", "OTAIL", "O600"),
        ("tail-empty", "OTAIL", "EMPTY"),
        ("lead-empty", "O600", "EMPTY"),
        ("full-empty", "OFULL", "EMPTY"),
    ]
    tests = [paired_test(vec[a], vec[b], name) for name, a, b in specs]
    by_name = {t["comparison"]: t for t in tests}

    orig = {k: by_name[k]["p"] for k in ("full-lead", "full-empty", "lead-empty")}
    tail = {k: by_name[k]["p"] for k in ("full-tail", "tail-lead", "tail-empty")}
    all6 = {t["comparison"]: t["p"] for t in tests}
    for name, adj in (("original", holm(orig)), ("tail", holm(tail)), ("all6", holm(all6))):
        for key, value in adj.items():
            by_name[key].setdefault("holm", {})[name] = value

    result = {
        "n_questions": len(qids),
        "conditions": conditions,
        "material_tokens": {
            "full": round(statistics.mean(r["ofull_tokens"] for r in materials.values()), 1),
            "leading_o600": round(statistics.mean(r["o600_tokens"] for r in materials.values()), 1),
            "trailing_otail": round(statistics.mean(r["otail_tokens"] for r in materials.values()), 1),
        },
        "paired_tests": tests,
        "bootstrap": {"seed": SEED, "reps": 10000, "method": "paired percentile bootstrap"},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "retention_198_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
