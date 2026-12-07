from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.open_math import answers_equivalent, parse_math_answer  # noqa: E402


REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def gold_from(record: dict):
    candidates = record.get("candidates_base") or record.get("candidates")
    latex = candidates[record["gold_index"]]
    return parse_math_answer(f"Final answer: \\boxed{{{latex}}}")


def open_strict(text: str, gold) -> bool | None:
    if gold is None:
        return None
    pred = parse_math_answer(text or "")
    return bool(pred is not None and answers_equivalent(pred, gold))


def open_e2e(text: str, finalization: dict | None, gold) -> bool | None:
    if gold is None:
        return None
    if open_strict(text, gold):
        return True
    if finalization:
        pred = parse_math_answer(finalization.get("text") or "")
        return bool(pred is not None and answers_equivalent(pred, gold))
    return False


def extract_direct_label(text: str) -> int | None:
    """B-direct: accept only a full legal label, not the first 1-4 in prose."""
    t = (text or "").strip()
    m = re.fullmatch(r"(?:Final answer:\s*)?([1-4])[.)\s]*", t, re.I)
    return int(m.group(1)) - 1 if m else None


def extract_reason_label(text: str) -> int | None:
    """B-reason: last Final answer line; conflicting lines are ambiguous."""
    t = text or ""
    matches = re.findall(r"Final answer:\s*([1-4])", t, re.I)
    if not matches:
        return None
    if len(set(matches)) != 1:
        return None
    return int(matches[-1]) - 1


def main() -> None:
    records = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json") + read_jsonl(
        REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl"
    )

    diffs = []
    counters = defaultdict(lambda: defaultdict(int))
    rescored = []

    for r in records:
        gold = gold_from(r)
        old = {}
        new = {}

        # A
        old["A_strict"] = bool(r["A"].get("strict_correct"))
        new["A_strict"] = open_strict(r["A"].get("text", ""), gold)
        old["A_e2e"] = bool(r["A"].get("e2e_correct"))
        new["A_e2e"] = open_e2e(r["A"].get("text", ""), r["A"].get("finalization"), gold)

        # A masked
        old["A_masked_strict"] = bool(r["A_masked"].get("strict_correct"))
        new["A_masked_strict"] = open_strict(r["A_masked"].get("text", ""), gold)
        old["A_masked_e2e"] = bool(r["A_masked"].get("e2e_correct"))
        new["A_masked_e2e"] = open_e2e(
            r["A_masked"].get("text", ""), r["A_masked"].get("finalization"), gold
        )

        # B-direct base / near
        for key, field in (("B_direct_base", "B_direct_base"), ("B_direct_near", "B_direct_near")):
            old[key] = bool(r[field].get("correct"))
            new[key] = extract_direct_label(r[field].get("text", "")) == r["gold_index"]

        # B-reason base / near
        for key in ("B_reason_base", "B_reason_near"):
            old[key + "_strict"] = bool(r[key].get("strict_correct"))
            pred = extract_reason_label(r[key].get("text", ""))
            new[key + "_strict"] = pred == r["gold_index"]
            old[key + "_e2e"] = bool(r[key].get("correct"))
            if new[key + "_strict"]:
                new[key + "_e2e"] = True
            else:
                fin = r[key].get("finalization") or {}
                fin_pred = fin.get("prediction")
                new[key + "_e2e"] = fin_pred == r["gold_index"]

        # C-Reader and ReaderPlus are index-based; unchanged
        new["C_base"] = bool(r["C_base"].get("correct"))
        new["C_near"] = bool(r["C_near"].get("correct"))

        changed = {k: (old[k], new[k]) for k in old if old[k] != new[k]}
        if changed:
            diffs.append({"id": r["id"], "subject": r["subject"], "changed": changed})
        for k in old:
            if old[k] is None or new[k] is None:
                counters[k]["undecided"] += 1
                continue
            counters[k]["old"] += int(old[k])
            counters[k]["new"] += int(new[k])
            counters[k]["n"] += 1

        rescored.append(
            {
                "id": r["id"],
                "subject": r["subject"],
                "gold_index": r["gold_index"],
                "old": old,
                "new": new,
            }
        )

    (OUT / "SCORER_DIFF.jsonl").write_text(
        "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in diffs),
        encoding="utf-8",
    )
    (OUT / "RESCORED_1000.json").write_text(
        json.dumps({"count": len(rescored), "records": rescored}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = ["# 评分复算差异（P1-3）", "", f"题目数：{len(records)}", ""]
    lines.append("| 条件 | 旧正确 | 新正确 | 变化 |")
    lines.append("|---|---:|---:|---:|")
    for k, v in counters.items():
        n = v["n"]
        lines.append(
            f"| {k} | {v['old']}/{n} ({v['old']/n*100:.2f}%) | "
            f"{v['new']}/{n} ({v['new']/n*100:.2f}%) | {v['new']-v['old']:+d} |"
        )
    lines.append("")
    lines.append(f"发生变化的题目数：{len(diffs)}")
    (OUT / "SCORER_REGRESSION.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps(
        {k: {"old": v["old"], "new": v["new"], "n": v["n"]} for k, v in counters.items()},
        ensure_ascii=False,
        indent=2,
    ))
    print("changed questions:", len(diffs))


if __name__ == "__main__":
    main()
