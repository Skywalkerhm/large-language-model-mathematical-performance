from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.open_math import parse_math_answer  # noqa: E402


REPORTS = ROOT / "reports"
AUDIT = REPORTS / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def classify(system: str, rec: dict) -> dict:
    if system == "native":
        truncated = bool(rec.get("truncated"))
        text = rec.get("text") or ""
        parseable = parse_math_answer(text) is not None
        return {"truncated": truncated, "parseable": parseable}
    # readerplus
    solution = rec.get("solution") or ""
    route = rec.get("route")
    if route == "fast":
        return {"truncated": False, "parseable": True, "route": "fast"}
    return {
        "truncated": len(solution) >= 4000,  # proxy; solution max is 1024 tokens
        "parseable": rec.get("native_final_index") is not None,
        "route": "slow",
    }


def main() -> None:
    packet = read_jsonl(AUDIT / "BLIND_REVIEW_PACKET.jsonl")
    rq3 = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")
        + read_jsonl(REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl")
    }
    rp = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json")
        + records_from(REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json")
    }

    rows = []
    for case in packet:
        i = case["id"]
        wrong_system = "readerplus" if case["class"] == "native_correct_reader_wrong" else "native"
        rec = rp[i] if wrong_system == "readerplus" else rq3[i]["B_reason_base"]
        info = classify(wrong_system, rec)
        if info["truncated"]:
            cat = "truncation"
        elif not info["parseable"]:
            cat = "extraction_failure"
        else:
            cat = "genuine_difference"
        rows.append({
            "id": i, "class": case["class"], "wrong_system": wrong_system,
            "category": cat, "detail": info,
        })

    by_cat = Counter(r["category"] for r in rows)
    by_class_cat = Counter((r["class"], r["category"]) for r in rows)
    summary = {
        "total": len(rows),
        "by_category": dict(by_cat),
        "by_class_and_category": {f"{k[0]}::{k[1]}": v for k, v in by_class_cat.items()},
        "note": "Automated first pass. Truncation uses B-reason truncated flag / slow-path proxy; extraction_failure = no parseable final answer; genuine_difference = parseable but wrong. Human verdict still required.",
    }
    with (AUDIT / "BLIND_REVIEW_AUTOPASS.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (AUDIT / "BLIND_REVIEW_AUTOPASS.json").write_text(
        json.dumps({"summary": summary, "records": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = ["# 分歧题自动初审（P1-4）", "", f"总数：{len(rows)}", "", "| 类别 | 数量 |", "|---|---:|"]
    for k, v in by_cat.items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "| 原分歧类型 | 自动类别 | 数量 |", "|---|---|---:|"]
    for (cls, cat), v in sorted(by_class_cat.items()):
        lines.append(f"| {cls} | {cat} | {v} |")
    lines += ["", "> 这是自动初审，truncation/extraction 可自动判定，genuine_difference 仍需人工盲审确认。"]
    (AUDIT / "BLIND_REVIEW_AUTOPASS.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
