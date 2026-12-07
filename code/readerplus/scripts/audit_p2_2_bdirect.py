from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def main() -> None:
    records = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json") + read_jsonl(
        REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl"
    )
    n = len(records)

    gold_pos = Counter(r["gold_index"] for r in records)
    out_pos = Counter()
    invalid = 0
    gen_tokens = Counter()
    text_shapes = Counter()
    pos_correct = defaultdict(lambda: [0, 0])

    for r in records:
        bd = r["B_direct_base"]
        text = (bd.get("text") or "").strip()
        gen_tokens[int(bd.get("generated_tokens") or 0)] += 1
        m = re.fullmatch(r"(?:Final answer:\s*)?([1-4])[.)\s]*", text, re.I)
        if m:
            pred = int(m.group(1)) - 1
            out_pos[pred] += 1
            text_shapes["bare_label"] += 1
        else:
            pred = None
            invalid += 1
            if text == "":
                text_shapes["empty"] += 1
            elif re.fullmatch(r"\s*[1-4]\s*", text):
                text_shapes["bare_label_other"] += 1
            else:
                text_shapes["other_text"] += 1
        g = r["gold_index"]
        pos_correct[g][1] += 1
        if pred == g:
            pos_correct[g][0] += 1

    result = {
        "n": n,
        "gold_position_counts": dict(sorted(gold_pos.items())),
        "output_position_counts": dict(sorted(out_pos.items())),
        "invalid_label_count": invalid,
        "invalid_label_rate": round(invalid / n * 100, 2),
        "generated_tokens_distribution": dict(sorted(gen_tokens.items())),
        "text_shapes": dict(text_shapes),
        "accuracy_by_gold_position": {
            str(k): {"correct": v[0], "n": v[1], "rate": round(v[0] / v[1] * 100, 2)}
            for k, v in sorted(pos_correct.items())
        },
        "thinking_config": "enable_thinking=False; do_sample=False; max_new_tokens=8",
    }
    (OUT / "B_DIRECT_AUDIT.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = ["# B-direct 接口核验（P2-2）", "", f"n={n}", ""]
    lines.append("## gold 位置分布")
    lines.append("")
    lines.append("| gold_index | 题数 |")
    lines.append("|---|---:|")
    for k, v in sorted(gold_pos.items()):
        lines.append(f"| {k} | {v} |")
    lines.append("")
    lines.append("## 输出位置分布")
    lines.append("")
    lines.append("| 输出标签 | 次数 |")
    lines.append("|---|---:|")
    for k, v in sorted(out_pos.items()):
        lines.append(f"| {k + 1} | {v} |")
    lines.append("")
    lines.append(f"- 无效标签：{invalid}/{n}（{invalid/n*100:.2f}%）")
    lines.append(f"- 文本形态：{dict(text_shapes)}")
    lines.append(f"- 生成 token 分布：{dict(sorted(gen_tokens.items()))}")
    lines.append("")
    lines.append("## 按 gold 位置的准确率")
    lines.append("")
    lines.append("| gold_index | 正确/题数 | 准确率 |")
    lines.append("|---|---:|---:|")
    for k, v in sorted(pos_correct.items(), key=lambda kv: kv[0]):
        lines.append(f"| {k} | {v[0]}/{v[1]} | {v[0]/v[1]*100:.2f}% |")
    (OUT / "B_DIRECT_AUDIT.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({k: result[k] for k in ["gold_position_counts", "output_position_counts",
                                             "invalid_label_rate", "text_shapes"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
