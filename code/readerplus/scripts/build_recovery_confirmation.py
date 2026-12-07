from __future__ import annotations

import csv
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

import torch


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

from readerplus.open_math import extract_final_answer, parse_math_answer  # noqa: E402

STUDY = ROOT / "study_recovery_confirm_v1"
DEV = STUDY / "development"
PROMPTS = STUDY / "prompts"
CHECKS = STUDY / "checks"
V2 = ROOT / "study_recovery_core_v2"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
RQ3 = ROOT / "reports" / "READERPLUS_HOLDOUT800_RQ3.jsonl"
SEALED = ROOT / "data" / "paired_math_v2" / "HOLDOUT800_SEALED.jsonl"

CONDITIONS = [
    ("DRAFT_OPT_32", "draft", True, 32),
    ("DRAFT_NOOPT_32", "draft", False, 32),
    ("EMPTY_OPT_32", "empty", True, 32),
    ("EMPTY_NOOPT_32", "empty", False, 32),
]
RUN_ORDER_SEED = 2026110301
SMOKE_SEED = 2026110302


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> None:
    if STUDY.exists():
        raise FileExistsError(f"{STUDY} already exists")
    for directory in (STUDY, DEV, PROMPTS, CHECKS, DEV / "tables"):
        directory.mkdir(parents=True, exist_ok=True)

    rq3 = read_jsonl(RQ3)
    sealed = {row["id"]: row for row in read_jsonl(SEALED)}
    if len(rq3) != 800 or len(sealed) != 800:
        raise ValueError(f"expected HOLDOUT800, got rq3={len(rq3)} sealed={len(sealed)}")
    if {row["id"] for row in rq3} != set(sealed):
        raise ValueError("HOLDOUT800 ID mismatch")

    development_ids = {
        row["question_id"]
        for row in read_jsonl(V2 / "development" / "questions.jsonl")
    }
    if development_ids & set(sealed):
        raise ValueError("confirmation set overlaps v2 development questions")

    questions = []
    candidates = []
    initial_runs = []
    classification = []
    for row in rq3:
        question = sealed[row["id"]]
        raw = row["A"]["text"]
        if parse_math_answer(raw) is not None:
            continue
        explicit = extract_final_answer(raw)
        if explicit:
            class_id = "explicit_conclusion_unparsed"
            class_description = "clear final conclusion exists but strict parser rejects its notation"
        elif int(row["A"].get("generated_tokens") or 0) >= 1024:
            class_id = "intermediate_only_truncated"
            class_description = "derivation reached the 1024-token cap without an explicit final conclusion"
        else:
            class_id = "intermediate_only_not_truncated"
            class_description = "no explicit final conclusion and the generation did not hit the cap"

        questions.append(
            {
                "question_id": row["id"],
                "subject": row["subject"],
                "question_text": question["question"],
                "reference_answer": question["boxed_answer"],
                "source": "paired_math_v2/HOLDOUT800_SEALED.jsonl",
                "source_split": "fresh_holdout",
                "question_sha256": text_hash(question["question"]),
                "draft_class": class_id,
            }
        )
        candidates.append(
            {
                "candidate_set_id": f"cand::{row['id']}",
                "question_id": row["id"],
                "candidates": row["candidates_base"],
                "correct_position": int(row["gold_index"]),
            }
        )
        initial_runs.append(
            {
                "question_id": row["id"],
                "raw_generated_text": raw,
                "generated_tokens": int(row["A"].get("generated_tokens") or 0),
                "input_tokens": int(row["A"].get("input_tokens") or 0),
                "elapsed_seconds": float(row["A"].get("seconds") or 0),
                "strict_prediction": None,
                "technical_status": "success",
                "trigger": True,
            }
        )
        classification.append(
            {
                "question_id": row["id"],
                "subject": row["subject"],
                "draft_class": class_id,
                "classification_note": class_description,
                "generated_tokens": int(row["A"].get("generated_tokens") or 0),
                "strict_parseable_final": 0,
                "explicit_final_text": explicit or "",
                "draft_sha256": text_hash(raw),
            }
        )

    if len(questions) != 201:
        raise ValueError(f"expected 201 strict triggers, got {len(questions)}")
    class_counts = {
        key: sum(row["draft_class"] == key for row in classification)
        for key in sorted({row["draft_class"] for row in classification})
    }
    if class_counts != {
        "explicit_conclusion_unparsed": 3,
        "intermediate_only_truncated": 198,
    }:
        raise ValueError(f"unexpected classification counts: {class_counts}")

    (DEV / "questions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in questions),
        encoding="utf-8",
    )
    (DEV / "candidates.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in candidates),
        encoding="utf-8",
    )
    (DEV / "initial_runs.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in initial_runs),
        encoding="utf-8",
    )
    with (DEV / "draft_classification.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(classification[0].keys()))
        writer.writeheader()
        writer.writerows(classification)

    primary_ids = [
        row["question_id"]
        for row in classification
        if row["draft_class"] == "intermediate_only_truncated"
    ]
    sensitivity_ids = [
        row["question_id"]
        for row in classification
        if row["draft_class"] == "explicit_conclusion_unparsed"
    ]

    smoke_ids = sorted(
        primary_ids,
        key=lambda qid: hashlib.sha256(
            f"{SMOKE_SEED}|{qid}".encode("utf-8")
        ).hexdigest(),
    )[:10]
    smoke_set = set(smoke_ids)

    def build_schedule(ids: list[str], filename: str, smoke_only: bool = False) -> int:
        rng = random.Random(RUN_ORDER_SEED)
        rows = []
        for question_order, qid in enumerate(ids):
            if smoke_only and qid not in smoke_set:
                continue
            conditions = CONDITIONS[:]
            rng.shuffle(conditions)
            for position, (condition_id, material, options, budget) in enumerate(conditions):
                rows.append(
                    {
                        "question_id": qid,
                        "condition_id": condition_id,
                        "material_type": material,
                        "options": int(options),
                        "max_new_tokens": budget,
                        "run_order": position,
                        "question_order": question_order,
                    }
                )
        path = CHECKS / filename if smoke_only else DEV / filename
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)

    primary_schedule = build_schedule(primary_ids, "schedule_primary.csv")
    sensitivity_schedule = build_schedule(
        sensitivity_ids, "schedule_sensitivity.csv"
    )
    smoke_schedule = build_schedule(
        primary_ids, "smoke_schedule.csv", smoke_only=True
    )
    if primary_schedule != 792 or sensitivity_schedule != 12 or smoke_schedule != 40:
        raise ValueError(
            f"unexpected schedule sizes: {primary_schedule}, {sensitivity_schedule}, {smoke_schedule}"
        )

    (CHECKS / "smoke_questions.json").write_text(
        json.dumps(
            {
                "seed": SMOKE_SEED,
                "selection_rule": "ascending SHA256(seed|question_id) from primary 198",
                "questions": smoke_ids,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    for name in ("system.txt", "initial.txt", "completion.txt"):
        shutil.copy2(V2 / "prompts" / name, PROMPTS / name)

    prereg = """# 固定草稿恢复确认研究：预注册

日期：2026-11-03  
状态：模型调用前锁定

## 研究边界

本轮把 `study_recovery_core_v2` 的 65 道开发触发题冻结为开发证据，不再用于确认性检验。

确认题来自 `paired_math_v2/HOLDOUT800_SEALED.jsonl` 中、在既有 RQ3 初始无选项作答中未形成严格可解析最终答案的题目。它们与开发 65 题重叠为 0。

说明：HOLDOUT800 在本项目其他研究中已出现，因此这里的“全新”严格指“未参与本轮草稿恢复开发分析”，不是“项目历史上从未接触过的数据”。

## 触发题与草稿分层

严格触发：初始 A 无选项输出的 `parse_math_answer` 为 `None`，共 201 题。

- `explicit_conclusion_unparsed`：草稿已有明确最终结论，但最终答案的记号无法被严格解析器接受，共 3 题。仅作敏感性分析。
- `intermediate_only_truncated`：草稿只有中间推导，未形成明确最终结论，并达到 1024-token 上限，共 198 题。作为主确认队列。

因此，主确认队列不包含“只是答案提取”的 3 题。

## 四个核心条件

所有条件固定 32 token：

- A = `DRAFT_OPT_32`
- B = `DRAFT_NOOPT_32`
- C = `EMPTY_OPT_32`
- D = `EMPTY_NOOPT_32`

补全提示沿用 v2：

```text
只输出一行：Final answer: <数学值>
不要输出解释、推导、步骤或其他文字。
```

不使用 512 档，不加入等长普通文本控制，不混入局部改错或等义改写。

## 预先锁定的主检验

主队列：198 道 `intermediate_only_truncated`。

两项主假设，均为双侧检验，alpha=0.05，Holm 校正两项：

1. **草稿收益**：`A−C`，有候选时保留原草稿是否优于空草稿。
2. **选项收益**：`A−B`，有原草稿时提供候选是否优于无候选。

统计：

- 正确性：统一 v2 评分器；
- 二元比较：精确 McNemar；
- 效应量及 95%CI：题级配对 bootstrap，10,000 次，种子 `2026103104`；
- 两项主检验做 Holm 校正。

## 次要分析

- `I=(A−B)−(C−D)`：草稿与选项的交互，题级差值 t 检验，不进入主 alpha。
- 201 题敏感性分析：把 3 道“已有结论但格式不合格”题重新纳入，重复相同两组比较。
- 学科分布、有效提交率、长度截断率、平均输出 token 和耗时只作描述。

## 判定规则

- 只有 Holm 校正后的主检验可用于确认性主张。
- 不显著只能写“未检出差异”，不能写“无差异”或“等效”。
- 3 题敏感性队列不足以单独支持确认性结论。

## 后续机制实验

如果确认轮支持草稿收益，再另建实验检验：

1. 在题目和候选固定时，对原草稿做一个关键数学关系的局部改错；
2. 做保持数学含义的等义改写；
3. 比较答案变化是否随关键关系改变而系统性变化。

该机制实验不并入本轮确认统计。
"""
    (STUDY / "PREREGISTRATION_CN.md").write_text(prereg, encoding="utf-8")

    audit = """# 原草稿结论审计

严格触发共 201 题。

## 已有明确结论但格式不合格（3 题）

| question_id | 原因 |
|---|---|
| paired_math_v2/number_theory/451.json | 已输出 `100100_b`，但严格解析器不接受进制下标 |
| paired_math_v2/number_theory/247.json | 已输出 `144_{62}`，但严格解析器不接受进制下标 |
| paired_math_v2/prealgebra/528.json | 已输出 `1:1`，但严格解析器不接受比值答案 |

## 只有中间推导（198 题）

- 198/198 均在 1024-token 上限处停止；
- 没有抽取出明确最终结论；
- 与开发 65 题无重叠。

## 备注

`paired_math_v2/geometry/135.json` 的文本里出现“the answer is”式措辞，但生成在 1024 token 处截断且没有完成结论，因此归入 `intermediate_only_truncated`，不归入“已有结论”。
"""
    (CHECKS / "draft_classification_audit.md").write_text(
        audit, encoding="utf-8"
    )

    manifest = {
        "study_version": "study_recovery_confirm_v1",
        "status": "built_not_run",
        "purpose": "fresh-trigger confirmation of draft and option effects",
        "development_reference": "study_recovery_core_v2",
        "model_path_or_id": str(MODEL),
        "model_revision_hash": digest(MODEL / "model.safetensors.index.json"),
        "tokenizer_revision_hash": digest(MODEL / "tokenizer.json"),
        "chat_template_hash": digest(MODEL / "chat_template.jinja"),
        "backend_and_version": f"transformers/torch, torch={torch.__version__}",
        "reasoning_mode": "enable_thinking=false",
        "prompt_version": "v2-terse-final-answer",
        "conditions": [row[0] for row in CONDITIONS],
        "strict_trigger_count": len(questions),
        "primary_count": len(primary_ids),
        "sensitivity_count": len(sensitivity_ids),
        "class_counts": class_counts,
        "development_overlap": 0,
        "seeds": {
            "run_order": RUN_ORDER_SEED,
            "smoke": SMOKE_SEED,
            "bootstrap": 2026103104,
        },
        "primary_hypotheses": ["A-C draft effect", "A-B option effect"],
        "alpha": 0.05,
        "correction": "Holm over 2 primary tests",
        "prompt_sha256": {
            name: digest(PROMPTS / f"{name}.txt")
            for name in ("system", "initial", "completion")
        },
    }
    (STUDY / "manifest.yaml").write_text(
        "\n".join(
            f"{key}: {json.dumps(value, ensure_ascii=False)}"
            for key, value in manifest.items()
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "study_dir": str(STUDY),
                "strict_triggers": len(questions),
                "class_counts": class_counts,
                "primary_schedule": primary_schedule,
                "sensitivity_schedule": sensitivity_schedule,
                "smoke_schedule": smoke_schedule,
                "smoke_questions": smoke_ids,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
