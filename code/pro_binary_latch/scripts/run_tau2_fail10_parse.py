"""Run flat and full-binary parsing on ten tau2 failures."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.judgment_client import evaluate_binary_tree, evaluate_flat  # noqa: E402
from src.profile import build_profile, compact_profile_text  # noqa: E402
from src.tree_spec import NODE_BY_ID, TREE  # noqa: E402


INPUT = ROOT / "data" / "tau2_fail10.json"
OUT_JSON = ROOT / "reports" / "tau2_fail10_parse.json"
OUT_JSONL = ROOT / "reports" / "tau2_fail10_parse.jsonl"
OUT_MD = ROOT / "reports" / "tau2_fail10_parse_summary.md"


def context_for(record: dict) -> str:
    return (
        "You are parsing a customer-service tool-use task. "
        "Judge only from the domain and the user's message. "
        "Do not invent identifiers, policies, or hidden facts.\n\n"
        f"DOMAIN: {record['domain']}\n\n"
        "USER REQUEST:\n"
        f"{record['first_user_message']}"
    )


def main() -> int:
    data = json.loads(INPUT.read_text(encoding="utf-8"))
    records = data["records"]
    outputs = []
    started_all = time.perf_counter()
    for index, record in enumerate(records, 1):
        context = context_for(record)
        tree_readings, tree_seconds = evaluate_binary_tree(context, TREE)
        flat, flat_seconds = evaluate_flat(context)
        profile = build_profile(tree_readings, nodes=TREE)
        output = {
            **record,
            "flat": flat,
            "tree": {
                "readings": tree_readings,
                "profile": profile,
                "profile_text": compact_profile_text(profile),
                "seconds": round(tree_seconds, 4),
                "question_count": len(TREE),
            },
            "flat_seconds": round(flat_seconds, 4),
        }
        outputs.append(output)
        print(
            f"[{index}/{len(records)}] {record['domain']}/{record['task_id']} "
            f"flat={flat['intent']['answer']} "
            f"tree={profile['primary_intent']} "
            f"risk={profile['risk_level']} "
            f"uncertain={len(profile['uncertain_nodes'])} "
            f"tree_s={tree_seconds:.2f} flat_s={flat_seconds:.2f}",
            flush=True,
        )

    summary = {
        "source": str(INPUT),
        "count": len(outputs),
        "tree_question_count": len(TREE),
        "flat_question_count": 8,
        "mean_tree_seconds": round(
            sum(item["tree"]["seconds"] for item in outputs) / len(outputs), 4
        ),
        "mean_flat_seconds": round(
            sum(item["flat_seconds"] for item in outputs) / len(outputs), 4
        ),
        "total_seconds": round(time.perf_counter() - started_all, 4),
        "records": outputs,
    }
    OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    OUT_JSONL.write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in outputs) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# tau2 失败题 10 题：二叉解析 Pilot",
        "",
        f"- 样本：{len(outputs)} 题（Airline 4、Retail 4、Telecom 2）",
        f"- 树节点：{len(TREE)} 个全量二分类问题",
        f"- 平均二叉解析耗时：{summary['mean_tree_seconds']:.2f}s",
        f"- 平均扁平解析耗时：{summary['mean_flat_seconds']:.2f}s",
        "",
        "| 域 | task_id | 扁平 intent | 二叉 primary intent | 风险 | 策略 | 确认 | 不确定节点数 |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    for item in outputs:
        p = item["tree"]["profile"]
        lines.append(
            f"| {item['domain']} | `{item['task_id'][:42]}` | "
            f"{item['flat']['intent']['answer']} | {p['primary_intent']} | "
            f"{p['risk_level']} | {p['needs_policy_check']} | "
            f"{p['needs_confirmation']} | {len(p['uncertain_nodes'])} |"
        )
    lines.extend(
        [
            "",
            "## 逐题 Profile",
            "",
        ]
    )
    for item in outputs:
        p = item["tree"]["profile"]
        lines.extend(
            [
                f"### {item['domain']} / `{item['task_id']}`",
                "",
                f"- 原始失败：{item['termination_reason']}，reward={item['reward']}",
                f"- 请求：{item['first_user_message'][:220].replace(chr(10), ' ')}",
                f"- `{item['tree']['profile_text']}`",
                f"- 不确定节点：{', '.join(p['uncertain_nodes']) or 'none'}",
                "",
            ]
        )
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nwrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
