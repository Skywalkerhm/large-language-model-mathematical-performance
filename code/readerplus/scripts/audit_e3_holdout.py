from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
AUDIT = REPORTS / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def main() -> None:
    routed = {r["id"]: r for r in records_from(REPORTS / "READERPLUS_P3_1024_T40.json")}
    slow = {r["id"]: r for r in read_jsonl(REPORTS / "READERPLUS_P3_1024_FORCE_SLOW.jsonl")}
    ids = [i for i in routed if i in slow]
    n = len(ids)

    f = {i: int(routed[i]["reader_no"]["answer_index"] == routed[i]["gold_index"]) for i in ids}
    s = {i: int(slow[i]["correct"]) for i in ids}
    g = {i: s[i] - f[i] for i in ids}
    conf = {i: float(routed[i]["reader_no"]["confidence"]) for i in ids}
    margin = {i: float(routed[i]["reader_no"]["margin"]) for i in ids}

    cells = {
        "fast_wrong_slow_right": sum(1 for i in ids if f[i] == 0 and s[i] == 1),
        "fast_right_slow_wrong": sum(1 for i in ids if f[i] == 1 and s[i] == 0),
        "both_right": sum(1 for i in ids if f[i] == 1 and s[i] == 1),
        "both_wrong": sum(1 for i in ids if f[i] == 0 and s[i] == 0),
    }
    mean_f = sum(f.values()) / n
    mean_s = sum(s.values()) / n
    mean_g = sum(g.values()) / n

    def rule_accuracy(order: list[str], q: float) -> float:
        k = round(q * n)
        upgrade = set(order[:k])
        correct = sum(f[i] + (g[i] if i in upgrade else 0) for i in ids)
        return round(correct / n * 100, 2)

    order_conf = sorted(ids, key=lambda i: (conf[i], i))
    order_margin = sorted(ids, key=lambda i: (margin[i], i))
    order_oracle = sorted(ids, key=lambda i: (-g[i], i))

    qs = [0.0, 0.25, 0.5, 0.75, 1.0]
    rows = []
    for q in qs:
        rows.append({
            "q": q,
            "random_expected": round((mean_f + q * mean_g) * 100, 2),
            "max_prob_rule": rule_accuracy(order_conf, q),
            "margin_rule": rule_accuracy(order_margin, q),
            "oracle": rule_accuracy(order_oracle, q),
        })

    result = {
        "dataset": "HOLDOUT200 (post-hoc replication; rules fixed on DEV200)",
        "n": n,
        "fast_accuracy": round(mean_f * 100, 2),
        "slow_accuracy": round(mean_s * 100, 2),
        "mean_net_gain_g": round(mean_g, 3),
        "cells": cells,
        "sweep": rows,
        "note": "Post-hoc: q values and routing signals were fixed before this run; no tuning on HOLDOUT200.",
    }
    (AUDIT / "E3_ROUTE_EVAL_HOLDOUT200.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = ["# E3 同比例路由对照（HOLDOUT200，事后复现）", "",
             f"n={n}，fast={mean_f*100:.2f}%，slow={mean_s*100:.2f}%，mean(g)={mean_g:.3f}", "",
             "## 四类题", "", "| 类别 | 题数 |", "|---|---:|"]
    for k, v in cells.items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## 同 q 对照", "",
              "| q | 随机期望 | max-prob 规则 | margin 规则 | oracle（诊断） |",
              "|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['q']} | {r['random_expected']}% | {r['max_prob_rule']}% | {r['margin_rule']}% | {r['oracle']}% |")
    lines += ["", "说明：q 与路由信号在 DEV200 固定，本表为 HOLDOUT200 上的事后复现，不是事前确认。"]
    (AUDIT / "E3_ROUTE_EVAL_HOLDOUT200.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
