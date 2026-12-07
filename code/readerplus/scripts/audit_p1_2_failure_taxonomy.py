from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.open_math import (  # noqa: E402
    answers_equivalent,
    extract_final_answer,
    extract_last_boxed,
    parse_math_answer,
)


REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def gold_from(record: dict):
    candidates = record.get("candidates_base") or record.get("candidates")
    return parse_math_answer(f"Final answer: \\boxed{{{candidates[record['gold_index']]}}}")


CATEGORY_LABELS = {
    "1_extracted_correct_missed": "1 明确正确但抽取/评分漏判",
    "2_format_noncompliant": "2 有答案线索但格式不符协议",
    "3_truncated_no_final": "3 截断且无明确最终答案",
    "4_wrong_final_answer": "4 明确错误的最终答案",
    "5_undecided": "5 等价判定未决 / gold 不可解析",
    "6_other": "6 其他无法分类",
}


def classify(record: dict, gold) -> dict:
    text = record["A"].get("text") or ""
    gen = int(record["A"].get("generated_tokens") or 0)
    boxed = extract_last_boxed(text)
    final = extract_final_answer(text)

    if gold is None:
        return {"category": "5_undecided", "reason": "gold_unparseable", "answer_text": final}

    if final is not None:
        parsed = parse_math_answer(text)
        if parsed is None:
            return {"category": "5_undecided", "reason": "answer_unparseable", "answer_text": final}
        if answers_equivalent(parsed, gold):
            return {"category": "1_extracted_correct_missed", "reason": "correct_but_missed", "answer_text": final}
        return {"category": "4_wrong_final_answer", "reason": "wrong_value", "answer_text": final}

    if gen >= 1022:
        return {"category": "3_truncated_no_final", "reason": "length_limit", "answer_text": None}

    tail = text[-600:]
    if re.search(r"(?i)(answer|therefore|thus|so the|hence)", tail):
        return {"category": "2_format_noncompliant", "reason": "answer_without_final_format", "answer_text": None}
    return {"category": "6_other", "reason": "no_answer_no_truncation", "answer_text": None}


def main() -> None:
    records = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json") + read_jsonl(
        REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl"
    )
    rows = []
    by_subject = defaultdict(Counter)
    by_category = Counter()
    total = 0
    for r in records:
        gold = gold_from(r)
        a_strict = None
        if gold is not None:
            pred = parse_math_answer(r["A"].get("text") or "")
            a_strict = bool(pred is not None and answers_equivalent(pred, gold))
        if a_strict:
            continue
        total += 1
        info = classify(r, gold)
        row = {
            "id": r["id"],
            "subject": r["subject"],
            "generated_tokens": int(r["A"].get("generated_tokens") or 0),
            "has_boxed": extract_last_boxed(r["A"].get("text") or "") is not None,
            "has_final_line": extract_final_answer(r["A"].get("text") or "") is not None,
            "category": info["category"],
            "reason": info["reason"],
            "answer_text": info["answer_text"],
        }
        rows.append(row)
        by_category[info["category"]] += 1
        by_subject[r["subject"]][info["category"]] += 1

    with (OUT / "A_FAILURE_TAXONOMY.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    lines = ["# A 失败六类分类（P1-2）", "", f"失败总数：{total}", ""]
    lines.append("| 类别 | 数量 | 占比 |")
    lines.append("|---|---:|---:|")
    for key, label in CATEGORY_LABELS.items():
        n = by_category[key]
        lines.append(f"| {label} | {n} | {n/total*100:.1f}% |")
    lines.append("")
    lines.append("## 分学科")
    lines.append("")
    lines.append("| 学科 | " + " | ".join(CATEGORY_LABELS[k] for k in CATEGORY_LABELS) + " |")
    lines.append("|---|" + "---:|" * len(CATEGORY_LABELS))
    for s, c in sorted(by_subject.items()):
        lines.append(f"| {s} | " + " | ".join(str(c[k]) for k in CATEGORY_LABELS) + " |")
    lines.append("")
    lines.append("## 分类规则")
    lines.append("")
    lines.append("- 1：输出含可解析最终答案且与 gold 等价，但 strict 判定漏掉。")
    lines.append("- 2：无协议格式的明确答案，但尾部出现 answer/therefore/thus 等线索。")
    lines.append("- 3：无最终答案且生成达到 1022 token 上限（截断）。")
    lines.append("- 4：输出含可解析最终答案但与 gold 不等价。")
    lines.append("- 5：gold 或答案无法解析，等价判定未决。")
    lines.append("- 6：其余无答案且未截断的情况。")
    (OUT / "A_FAILURE_TAXONOMY.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({"total_failures": total, "by_category": dict(by_category)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
