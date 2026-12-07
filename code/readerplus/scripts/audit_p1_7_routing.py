from __future__ import annotations

import json
from collections import defaultdict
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
    rq3 = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")
        + read_jsonl(REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl")
    }
    rp = records_from(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json") + records_from(
        REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json"
    )

    fast = [r for r in rp if r["route"] == "fast"]
    slow = [r for r in rp if r["route"] == "slow"]

    fast_loss = sum(
        1
        for r in fast
        if not r["correct"] and rq3[r["id"]]["B_reason_base"]["strict_correct"]
    )
    fast_gain = sum(
        1
        for r in fast
        if r["correct"] and not rq3[r["id"]]["B_reason_base"]["strict_correct"]
    )

    def slow_delta():
        corrected = worsened = unchanged_right = unchanged_wrong = 0
        for r in slow:
            before = int(r["reader_no"]["answer_index"] == r["gold_index"])
            after = int(r["correct"])
            if before and after:
                unchanged_right += 1
            elif before and not after:
                worsened += 1
            elif not before and after:
                corrected += 1
            else:
                unchanged_wrong += 1
        return {
            "unchanged_right": unchanged_right,
            "corrected": corrected,
            "worsened": worsened,
            "unchanged_wrong": unchanged_wrong,
            "net_gain": corrected - worsened,
        }

    fallback_called = [r for r in rp if r["fallback_called"]]
    fallback_applied = [r for r in rp if r["fallback_applied"]]
    fallback_net = sum(
        1 for r in fallback_applied if r["correct"] and r["fallback_choice"] == r["gold_index"]
    )
    conflicts = [r for r in rp if r["conflict"]]
    conflicts_correct = sum(1 for r in conflicts if r["correct"])
    corrected_conflicts = sum(1 for r in conflicts if r["corrected"] and r["correct"])
    wrong_corrections = sum(1 for r in conflicts if r["corrected"] and not r["correct"])

    by_subject = defaultdict(lambda: {"fast": 0, "fast_correct": 0, "slow": 0, "slow_correct": 0,
                                      "fast_loss": 0, "slow_corrected": 0, "slow_worsened": 0})
    for r in rp:
        s = r["subject"]
        b = by_subject[s]
        if r["route"] == "fast":
            b["fast"] += 1
            b["fast_correct"] += int(r["correct"])
            if not r["correct"] and rq3[r["id"]]["B_reason_base"]["strict_correct"]:
                b["fast_loss"] += 1
        else:
            b["slow"] += 1
            b["slow_correct"] += int(r["correct"])
            before = r["reader_no"]["answer_index"] == r["gold_index"]
            after = r["correct"]
            if not before and after:
                b["slow_corrected"] += 1
            if before and not after:
                b["slow_worsened"] += 1

    result = {
        "total": len(rp),
        "fast": {
            "count": len(fast),
            "correct": sum(int(r["correct"]) for r in fast),
            "accuracy": round(sum(int(r["correct"]) for r in fast) / len(fast) * 100, 2),
            "reader_wrong_but_Breason_right": fast_loss,
            "reader_right_but_Breason_wrong": fast_gain,
        },
        "slow": {
            "count": len(slow),
            "correct": sum(int(r["correct"]) for r in slow),
            "accuracy": round(sum(int(r["correct"]) for r in slow) / len(slow) * 100, 2),
            **slow_delta(),
        },
        "fallback": {
            "called": len(fallback_called),
            "applied": len(fallback_applied),
            "applied_correct": fallback_net,
        },
        "conflict": {
            "count": len(conflicts),
            "correct_after": conflicts_correct,
            "corrected": sum(1 for r in conflicts if r["corrected"]),
            "corrected_correct": corrected_conflicts,
            "corrected_wrong": wrong_corrections,
        },
        "by_subject": dict(sorted(by_subject.items())),
    }
    (OUT / "ROUTING_DIAGNOSTICS.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = ["# ReaderPlus 路由诊断（P1-7）", "", f"总题数：{result['total']}", ""]
    lines.append("## fast / slow")
    lines.append("")
    lines.append("| 路径 | 题数 | 正确 | 准确率 |")
    lines.append("|---|---:|---:|---:|")
    lines.append(f"| fast | {len(fast)} | {result['fast']['correct']} | {result['fast']['accuracy']}% |")
    lines.append(f"| slow | {len(slow)} | {result['slow']['correct']} | {result['slow']['accuracy']}% |")
    lines.append("")
    lines.append(f"- fast 中 Reader 错但 B-reason 对：**{fast_loss}**")
    lines.append(f"- fast 中 Reader 对但 B-reason 错：**{fast_gain}**")
    lines.append("")
    lines.append("## slow path 相对初始 Reader")
    lines.append("")
    lines.append("| 初始→最终 | 题数 |")
    lines.append("|---|---:|")
    for k in ["unchanged_right", "corrected", "worsened", "unchanged_wrong"]:
        lines.append(f"| {k} | {result['slow'][k]} |")
    lines.append(f"| net_gain | {result['slow']['net_gain']} |")
    lines.append("")
    lines.append("## fallback 与冲突")
    lines.append("")
    lines.append(f"- fallback 调用 {result['fallback']['called']}，应用 {result['fallback']['applied']}，其中正确 {result['fallback']['applied_correct']}")
    lines.append(f"- 冲突 {result['conflict']['count']}，修正 {result['conflict']['corrected']}，修正后正确 {result['conflict']['corrected_correct']}，修正后错误 {result['conflict']['corrected_wrong']}")
    (OUT / "ROUTING_DIAGNOSTICS.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({k: result[k] for k in ["fast", "slow", "fallback", "conflict"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
