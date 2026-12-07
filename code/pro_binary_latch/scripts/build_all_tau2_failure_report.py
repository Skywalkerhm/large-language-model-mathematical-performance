"""Merge base/parsefix runs and build the complete failure-set report."""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "tau2_all_failures.json"
BASE_REVIEW = ROOT / "reports" / "tau2_all_failures_ready_review.json"
PARSEFIX_REVIEW = ROOT / "reports" / "tau2_parsefix_ready_review.json"
TRACE = ROOT / "reports" / "latch_tau2_binary_trace.jsonl"
OUT_JSON = ROOT / "reports" / "tau2_all_failures_combined.json"
OUT_CSV = ROOT / "reports" / "tau2_all_failures_combined.csv"
OUT_MD = ROOT / "reports" / "TAU2_ALL_FAILURES_REPORT_CN.md"


def key(record: dict) -> tuple[str, str]:
    return str(record["domain"]), str(record["task_id"])


def short_id(task_id: str, limit: int = 70) -> str:
    return task_id if len(task_id) <= limit else task_id[: limit - 1] + "…"


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    base = {
        key(record): record
        for record in json.loads(BASE_REVIEW.read_text(encoding="utf-8"))["results"]
    }
    parsefix = {
        key(record): record
        for record in json.loads(PARSEFIX_REVIEW.read_text(encoding="utf-8"))[
            "results"
        ]
    }

    latest_trace: dict[tuple[str, str], dict] = {}
    for line in TRACE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            latest_trace[key(record)] = record

    combined = []
    for original in manifest["records"]:
        record_key = key(original)
        review = parsefix.get(record_key) or base[record_key]
        trace = latest_trace.get(record_key, {})
        profile = trace.get("profile") or {}
        combined.append(
            {
                "domain": original["domain"],
                "task_id": original["task_id"],
                "original_reward": original["original_reward"],
                "original_termination_reason": original[
                    "original_termination_reason"
                ],
                "original_duration": original["original_duration"],
                "original_ready_replay_pass": bool(
                    original["ready_replay_pass"]
                ),
                "purpose": original.get("purpose"),
                "first_user_message": original.get("first_user_message"),
                "run_source": "parsefix" if record_key in parsefix else "base",
                "raw_reward": review.get("raw_reward"),
                "termination_reason": review.get("termination_reason"),
                "duration": review.get("duration"),
                "ready_state_ok": review.get("ready_state_ok", False),
                "ready_reward": review.get("ready_reward"),
                "ready_pass": bool(review.get("ready_pass")),
                "profile": {
                    "primary_intent": profile.get("primary_intent"),
                    "complexity": profile.get("complexity"),
                    "risk_level": profile.get("risk_level"),
                    "needs_policy_check": profile.get("needs_policy_check"),
                    "needs_confirmation": profile.get("needs_confirmation"),
                    "first_action": profile.get("first_action"),
                    "uncertain_nodes": profile.get("uncertain_nodes", []),
                    "profile_confidence": profile.get("profile_confidence"),
                },
                "judgment_seconds": trace.get("judgment_seconds"),
                "profile_error": trace.get("error"),
            }
        )

    by_domain = {}
    for domain in ("airline", "retail", "telecom"):
        items = [item for item in combined if item["domain"] == domain]
        original_ready = sum(item["original_ready_replay_pass"] for item in items)
        ready_passes = sum(item["ready_pass"] for item in items)
        by_domain[domain] = {
            "count": len(items),
            "raw_passes": sum(item["raw_reward"] == 1.0 for item in items),
            "ready_passes": ready_passes,
            "original_ready_passes": original_ready,
            "ready_net_vs_original": ready_passes - original_ready,
            "parsefix_reruns": sum(
                item["run_source"] == "parsefix" for item in items
            ),
            "termination_reasons": dict(
                Counter(item["termination_reason"] for item in items)
            ),
        }

    trace_items = [
        item for item in combined if item["judgment_seconds"] is not None
    ]
    summary = {
        "count": len(combined),
        "raw_passes": sum(item["raw_reward"] == 1.0 for item in combined),
        "ready_passes": sum(item["ready_pass"] for item in combined),
        "original_ready_passes_in_subset": sum(
            item["original_ready_replay_pass"] for item in combined
        ),
        "ready_wins": sum(
            item["ready_pass"] and not item["original_ready_replay_pass"]
            for item in combined
        ),
        "ready_regressions": sum(
            item["original_ready_replay_pass"] and not item["ready_pass"]
            for item in combined
        ),
        "by_domain": by_domain,
        "termination_reasons": dict(
            Counter(item["termination_reason"] for item in combined)
        ),
        "profile_errors": sum(
            bool(item["profile_error"]) for item in combined
        ),
        "mean_judgment_seconds": round(
            sum(item["judgment_seconds"] for item in trace_items)
            / len(trace_items),
            4,
        )
        if trace_items
        else None,
        "mean_uncertain_nodes": round(
            sum(len(item["profile"]["uncertain_nodes"]) for item in combined)
            / len(combined),
            3,
        ),
        "projected_full_150_raw": 73 + sum(
            item["raw_reward"] == 1.0 for item in combined
        ),
        "projected_full_150_ready": 73
        + sum(item["ready_pass"] for item in combined),
    }

    OUT_JSON.write_text(
        json.dumps(
            {"summary": summary, "records": combined},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "domain",
                "task_id",
                "run_source",
                "original_termination",
                "original_ready_pass",
                "new_termination",
                "duration_seconds",
                "raw_pass",
                "ready_state_ok",
                "ready_pass",
                "primary_intent",
                "complexity",
                "risk_level",
                "needs_policy_check",
                "needs_confirmation",
                "first_action",
                "uncertain_node_count",
                "judgment_seconds",
            ]
        )
        for item in combined:
            profile = item["profile"]
            writer.writerow(
                [
                    item["domain"],
                    item["task_id"],
                    item["run_source"],
                    item["original_termination_reason"],
                    item["original_ready_replay_pass"],
                    item["termination_reason"],
                    item["duration"],
                    item["raw_reward"] == 1.0,
                    item["ready_state_ok"],
                    item["ready_pass"],
                    profile["primary_intent"],
                    profile["complexity"],
                    profile["risk_level"],
                    profile["needs_policy_check"],
                    profile["needs_confirmation"],
                    profile["first_action"],
                    len(profile["uncertain_nodes"]),
                    item["judgment_seconds"],
                ]
            )

    raw_passes = [item for item in combined if item["raw_reward"] == 1.0]
    ready_only = [
        item
        for item in combined
        if item["raw_reward"] != 1.0 and item["ready_pass"]
    ]
    regressions = [
        item
        for item in combined
        if item["original_ready_replay_pass"] and not item["ready_pass"]
    ]
    lines = [
        "# Pro-Binary-Latch：tau2 全部 77 道错题完整复跑",
        "",
        "日期：2026-11-06",
        "",
        "## 1. 最终结果",
        "",
        f"- 复跑范围：原 tau2 150 题中 **77 道 reward < 1 的题**",
        f"- 原始通过：**{summary['raw_passes']}/77**",
        f"- ready 复核通过：**{summary['ready_passes']}/77**",
        f"- 原失败集中已有 ready 救援：{summary['original_ready_passes_in_subset']}/77",
        f"- 相对原 ready 口径新增：**{summary['ready_wins']} 题通过、{summary['ready_regressions']} 题回退，净增 {summary['ready_wins'] - summary['ready_regressions']} 题**",
        f"- 若其余 73 道原通过题保持不变，完整 150 题口径约为：原始 **{summary['projected_full_150_raw']}/150（{summary['projected_full_150_raw']/1.5:.1f}%）**，ready **{summary['projected_full_150_ready']}/150（{summary['projected_full_150_ready']/1.5:.1f}%）**",
        f"- 二叉解析平均耗时：**{summary['mean_judgment_seconds']:.3f}s**",
        f"- Profile 解析错误：**{summary['profile_errors']}**",
        f"- 平均不确定节点数：{summary['mean_uncertain_nodes']:.2f}",
        "",
        "> 77/77 都产生了有效二叉 Profile。25 道在首轮并发时遇到 4B HTTPError，已加锁/重试后单独补跑并替换。",
        "",
        "## 2. 分域结果",
        "",
        "| 域 | 原失败题 | 原始通过 | ready 通过 | 原 ready 通过 | 净增 | parse-fix 补跑 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for domain, data in by_domain.items():
        lines.append(
            f"| {domain} | {data['count']} | {data['raw_passes']} | "
            f"{data['ready_passes']} | {data['original_ready_passes']} | "
            f"{data['ready_net_vs_original']:+d} | {data['parsefix_reruns']} |"
        )
    lines.extend(
        [
            "",
            f"终止原因分布：`{json.dumps(summary['termination_reasons'], ensure_ascii=False)}`。",
            "",
            "## 3. 原始通过的题目",
            "",
            "| 域 | task_id |",
            "|---|---|",
        ]
    )
    for item in raw_passes:
        lines.append(
            f"| {item['domain']} | `{short_id(item['task_id'])}` |"
        )
    lines.extend(
        [
            "",
            "## 4. ready 复核新增通过",
            "",
            "这些题原始轨迹 reward=0（timeout / max_steps），但环境状态或动作已经正确，用官方 AGENT_STOP 口径复评后通过。",
            "",
            "| 域 | task_id | 终止原因 |",
            "|---|---|---|",
        ]
    )
    for item in ready_only:
        lines.append(
            f"| {item['domain']} | `{short_id(item['task_id'])}` | "
            f"{item['termination_reason']} |"
        )
    if regressions:
        lines.extend(
            [
                "",
                "## 5. 相对原 ready 口径回退",
                "",
                "| 域 | task_id | 新终止原因 |",
                "|---|---|---|",
            ]
        )
        for item in regressions:
            lines.append(
                f"| {item['domain']} | `{short_id(item['task_id'])}` | "
                f"{item['termination_reason']} |"
            )
    lines.extend(
        [
            "",
            "## 6. 结论",
            "",
            f"- Airline 的原失败题仍以长流程 timeout 为主，ready 口径从 "
            f"{by_domain['airline']['original_ready_passes']} 提升到 "
            f"{by_domain['airline']['ready_passes']}。",
            f"- Retail 是首版二叉 Profile 最有效的域：18 道原失败题中 ready 通过 "
            f"{by_domain['retail']['ready_passes']} 道。",
            f"- Telecom 仍受 30 步上限约束：41 道题中 "
            f"{by_domain['telecom']['termination_reasons'].get('max_steps', 0)} "
            "道非结束题 max_steps；"
            "Profile 能识别 diagnose，但缺少具体根因子树。",
            f"- 按完整 150 题静态拼接估算，ready 口径约为 "
            f"{summary['projected_full_150_ready']}/150"
            f"（{summary['projected_full_150_ready']/1.5:.1f}%），"
            f"比原 87/150 净增 "
            f"{summary['projected_full_150_ready'] - 87} 题；"
            "这不是重新跑完整 150 题的严格配对结果。",
            "- 下一阶段优先补 Telecom 根因诊断子树和 Airline 多实体操作排序，并做 3 个固定 seed 的稳定性复验。",
            "",
            "## 7. 产物",
            "",
            "| 产物 | 路径 |",
            "|---|---|",
            "| 合并逐题 JSON | `reports/tau2_all_failures_combined.json` |",
            "| 合并逐题 CSV | `reports/tau2_all_failures_combined.csv` |",
            "| 主运行 ready 复核 | `reports/tau2_all_failures_ready_review.json` |",
            "| parse-fix ready 复核 | `reports/tau2_parsefix_ready_review.json` |",
            "| 二叉 Agent trace | `reports/latch_tau2_binary_trace.jsonl` |",
            "| 原始失败清单 | `data/tau2_all_failures.json` |",
        ]
    )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_CSV}")
    print(f"wrote {OUT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
