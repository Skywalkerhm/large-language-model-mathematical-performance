# -*- coding: utf-8 -*-
"""E5 analysis: per-position accuracy under re-shuffled candidates vs the original order."""
from __future__ import annotations

import io
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def perpos(rows, pos_key):
    tab = defaultdict(lambda: [0, 0])
    for r in rows:
        p = r[pos_key]
        tab[p][1] += 1
        tab[p][0] += int(bool(r["correct"]))
    return {p: {"correct": v[0], "n": v[1], "acc": round(v[0] / v[1] * 100, 2)} for p, v in sorted(tab.items())}


def main():
    new = rj(ROOT / "study_supplementary" / "e5" / "raw" / "e5_runs.jsonl")
    order = json.loads((ROOT / "study_supplementary" / "e5" / "order_map.json").read_text(encoding="utf-8"))
    for r in new:
        r["new_pos"] = order[r["question_id"]]["new"]
    old_rows = []
    cands = {r["question_id"]: r for r in rj(ROOT / "study_recovery_confirm_v1" / "development" / "candidates.jsonl")}
    qids = set(order)
    for r in rj(ROOT / "study_recovery_confirm_v1" / "development" / "primary_runs.jsonl"):
        if r["question_id"] in qids and r["condition_id"] in ("DRAFT_OPT_32", "EMPTY_OPT_32"):
            old_rows.append({"question_id": r["question_id"], "condition": r["condition_id"],
                             "correct": bool(r["correct"]), "old_pos": int(cands[r["question_id"]]["correct_position"]) + 1})
    out = {"n_questions": len(order), "new_runs": len(new), "old_runs": len(old_rows),
           "new_per_position": perpos(new, "new_pos"),
           "old_per_position": perpos(old_rows, "old_pos")}
    (ROOT / "study_supplementary" / "e5" / "e5_results.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
