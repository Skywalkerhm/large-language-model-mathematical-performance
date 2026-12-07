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
    c4 = {r["id"]: r for r in records_from(AUDIT / "C4_READER_DEV200.json")}
    slow = {r["id"]: r for r in read_jsonl(REPORTS / "READERPLUS_200_FORCE_SLOW.jsonl")}
    ids = [i for i in c4 if i in slow]
    n = len(ids)

    f = {i: int(c4[i]["correct"]) for i in ids}
    s = {i: int(slow[i]["correct"]) for i in ids}
    g = {i: s[i] - f[i] for i in ids}
    conf = {i: float(c4[i]["confidence"]) for i in ids}
    margin = {i: float(c4[i]["margin"]) for i in ids}

    cells = {
        "fast_wrong_slow_right": sum(1 for i in ids if f[i] == 0 and s[i] == 1),
        "fast_right_slow_wrong": sum(1 for i in ids if f[i] == 1 and s[i] == 0),
        "both_right": sum(1 for i in ids if f[i] == 1 and s[i] == 1),
        "both_wrong": sum(1 for i in ids if f[i] == 0 and s[i] == 0),
    }
    mean_f = sum(f.values()) / n
    mean_s = sum(s.values()) / n
    mean_g = sum(g.values()) / n

    def rule_accuracy(order: list[str], q: float) -> dict:
        k = round(q * n)
        upgrade = set(order[:k])
        correct = sum(f[i] + (g[i] if i in upgrade else 0) for i in ids)
        return {
            "q": q,
            "upgrade_n": k,
            "accuracy": round(correct / n * 100, 2),
            "upgrade_mean_g": round(sum(g[i] for i in upgrade) / k, 3) if k else None,
        }

    # Deployable signals: lowest confidence / smallest margin get upgraded first.
    order_conf = sorted(ids, key=lambda i: (conf[i], i))
    order_margin = sorted(ids, key=lambda i: (margin[i], i))
    # Oracle-g: upgrade questions where slow helps most (diagnostic only).
    order_oracle_g = sorted(ids, key=lambda i: (-g[i], i))
    # Oracle-f: upgrade fast-wrong questions first (diagnostic only).
    order_oracle_f = sorted(ids, key=lambda i: (f[i], -g[i], i))

    qs = [0.0, 0.25, 0.5, 0.75, 1.0]
    rows = []
    for q in qs:
        rows.append(
            {
                "q": q,
                "random_expected": round((mean_f + q * mean_g) * 100, 2),
                "max_prob_rule": rule_accuracy(order_conf, q)["accuracy"],
                "margin_rule": rule_accuracy(order_margin, q)["accuracy"],
                "oracle_g": rule_accuracy(order_oracle_g, q)["accuracy"],
                "oracle_f": rule_accuracy(order_oracle_f, q)["accuracy"],
            }
        )

    result = {
        "n": n,
        "fast_accuracy": round(mean_f * 100, 2),
        "slow_accuracy": round(mean_s * 100, 2),
        "mean_net_gain_g": round(mean_g, 3),
        "cells": cells,
        "sweep": rows,
        "note": "Random expected = mean(f) + q*mean(g). Rules upgrade the q fraction with lowest confidence / smallest margin. oracle_g and oracle_f use gold and are diagnostics only.",
    }
    (AUDIT / "E3_ROUTE_EVAL_DEV200.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = ["# E3 同比例路由对照（DEV200）", "",
             f"n={n}，fast={mean_f*100:.2f}%，slow={mean_s*100:.2f}%，mean(g)={mean_g:.3f}", "",
             "## 四类题", "", "| 类别 | 题数 |", "|---|---:|"]
    for k, v in cells.items():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## 同 q 对照", "",
              "| q | 随机期望 | max-prob 规则 | margin 规则 | oracle-g（诊断上界） | oracle-f（诊断） |",
              "|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(
            f"| {r['q']} | {r['random_expected']}% | {r['max_prob_rule']}% | "
            f"{r['margin_rule']}% | {r['oracle_g']}% | {r['oracle_f']}% |"
        )
    lines += ["", "说明：max-prob/margin 是可部署信号；oracle-g/oracle-f 读取 gold，仅作上界诊断。"]
    (AUDIT / "E3_ROUTE_EVAL_DEV200.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
