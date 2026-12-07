from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "study_recovery_confirm_v1"
STUDY = ROOT / "study_recovery_mechanism_v1"
DEV = STUDY / "development"
PROMPTS = STUDY / "prompts"
CHECKS = STUDY / "checks"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
SAMPLE_SEED = 2026110303
SAMPLE_N = 60
EXCERPT_TOKENS = 600


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def allocate_subjects(counts: dict[str, int], total: int) -> dict[str, int]:
    population = sum(counts.values())
    raw = {subject: count * total / population for subject, count in counts.items()}
    allocation = {subject: math.floor(value) for subject, value in raw.items()}
    remaining = total - sum(allocation.values())
    order = sorted(
        raw,
        key=lambda subject: (raw[subject] - allocation[subject], subject),
        reverse=True,
    )
    for subject in order[:remaining]:
        allocation[subject] += 1
    return allocation


def truncate_to_paragraph(text: str, tokenizer, max_tokens: int) -> str:
    ids = tokenizer.encode(text, add_special_tokens=False)
    if len(ids) <= max_tokens:
        return text
    clipped = tokenizer.decode(ids[:max_tokens], skip_special_tokens=True)
    floor = int(max_tokens * 0.75)
    candidates = []
    for marker in ("\n\n", "\n", ". "):
        position = clipped.rfind(marker)
        if position >= 0:
            length = len(tokenizer.encode(clipped[:position], add_special_tokens=False))
            if length >= floor:
                candidates.append(clipped[:position].strip())
    if candidates:
        return max(candidates, key=len)
    return clipped.strip()


def main() -> None:
    if STUDY.exists():
        raise FileExistsError(f"{STUDY} already exists")
    for directory in (STUDY, DEV, PROMPTS, CHECKS, DEV / "tables"):
        directory.mkdir(parents=True, exist_ok=True)

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    questions = {
        row["question_id"]: row for row in read_jsonl(BASE / "development" / "questions.jsonl")
    }
    candidates = {
        row["question_id"]: row for row in read_jsonl(BASE / "development" / "candidates.jsonl")
    }
    drafts = {
        row["question_id"]: row["raw_generated_text"]
        for row in read_jsonl(BASE / "development" / "initial_runs.jsonl")
    }
    primary = [
        row
        for row in questions.values()
        if row["draft_class"] == "intermediate_only_truncated"
    ]
    subject_counts = Counter(row["subject"] for row in primary)
    allocation = allocate_subjects(dict(subject_counts), SAMPLE_N)
    selected_ids = []
    for subject in sorted(subject_counts):
        subject_ids = sorted(
            [row["question_id"] for row in primary if row["subject"] == subject],
            key=lambda qid: hashlib.sha256(
                f"{SAMPLE_SEED}|{qid}".encode("utf-8")
            ).hexdigest(),
        )
        selected_ids.extend(subject_ids[: allocation[subject]])
    selected_ids = sorted(selected_ids)
    if len(selected_ids) != SAMPLE_N:
        raise ValueError(f"expected {SAMPLE_N} selected questions")

    rows = []
    for qid in selected_ids:
        question = questions[qid]
        excerpt = truncate_to_paragraph(drafts[qid], tokenizer, EXCERPT_TOKENS)
        rows.append(
            {
                "question_id": qid,
                "subject": question["subject"],
                "question_text": question["question_text"],
                "reference_answer": question["reference_answer"],
                "candidates": candidates[qid]["candidates"],
                "correct_position": candidates[qid]["correct_position"],
                "original_draft_excerpt": excerpt,
                "original_draft_sha256": hashlib.sha256(
                    excerpt.encode("utf-8")
                ).hexdigest(),
                "original_draft_excerpt_tokens": len(
                    tokenizer.encode(excerpt, add_special_tokens=False)
                ),
            }
        )
    (DEV / "mechanism_questions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    with (CHECKS / "selection.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "question_id",
                "subject",
                "original_draft_excerpt_tokens",
                "original_draft_sha256",
            ],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: row[key]
                    for key in writer.fieldnames
                }
            )

    for name in ("system.txt", "initial.txt", "completion.txt"):
        shutil.copy2(BASE / "prompts" / name, PROMPTS / name)

    prereg = """# 草稿数学内容机制实验：预注册

日期：2026-11-03  
状态：4B 评测前锁定

## 目的

确认轮已经证明：在“只有中间推导”的草稿上，保留草稿和提供候选都显著提高最终答案正确率。本实验检验这些收益是否对草稿中的关键数学关系敏感。

## 样本

- 从 `study_recovery_confirm_v1` 的 198 道主确认题中，按学科分层、固定种子 `2026110303` 抽取 60 题。
- 原始草稿统一截断到约 600 token，并尽量停在段落或句子边界。
- 固定原题和四候选；只改变草稿材料。

## 三种草稿条件

所有条件均提供候选答案，统一 32-token 简短输出提示：

- O = `ORIGINAL_OPT_32`：原始草稿摘录。
- P = `PARAPHRASE_OPT_32`：等义改写，保留所有数学表达式、数值、变量和步骤顺序，只改变自然语言表述。
- M = `MUTATED_OPT_32`：局部关系改错，只改变一个关键数学关系，其余内容尽量保持不变。

不运行 512 档，不加入空草稿条件。

## 构造成本与评测分离

- 等义改写和局部改错使用 DeepSeek 作为离线文本编辑器；
- DeepSeek 不参与 4B 评测；
- 所有 API 输入、输出、token 和耗时保留；
- 构造提示不提供 gold answer 或正确选项位置；
- 不能把 DeepSeek 的答案当作 4B 的答案。

## 自动验收

### 等义改写

- 数学表达式序列与原文一致；
- 题外数值序列一致；
- 不出现 `Final answer`；
- 长度位于原文的 0.70–1.30 倍。

### 局部改错

- 至少有一个数学表达式发生改变；
- 改变的数学关系在改写前后都明确可见；
- 不出现 `Final answer`；
- 长度位于原文的 0.70–1.30 倍；
- 采用“一个关键关系改变”，不批量替换所有数字。

自动验收失败的重写必须重新生成或排除，不能直接进入 4B 评测。

## 主检验

样本量：60 道配对题。双侧精确 McNemar，alpha=0.05。

**主假设：等义改写正确率高于局部改错正确率，即 `P−M > 0`。**

原因：O 是共同参照；`(O−M)−(O−P)=P−M`，因此直接比较 P 与 M 可以检验“关键数学关系改变是否比仅改变措辞更影响最终答案”。

## 可解释性保护条件

若 `O−P` 低于 −10pp，说明等义改写本身破坏了草稿，本实验不能用于支持数学内容机制，应视为构造失败。

## 次要分析

- `O−M`：关系改错造成的准确率下降；
- `O−P`：仅改变措辞造成的准确率变化；
- 两项次要 McNemar 做 Holm 校正；
- 报告条件准确率、有效提交率、长度截断、输出 token 和耗时。

## 判定边界

- 只有主检验显著且等义改写保护条件通过，才能说“草稿中的关键数学关系会系统性影响最终答案”。
- 即使主检验通过，也只能支持“模型使用草稿中的数学关系”，不能直接说明内部机制。
- 构造失败、不显著或替代解释都必须原样报告。
"""
    (STUDY / "PREREGISTRATION_CN.md").write_text(prereg, encoding="utf-8")

    manifest = {
        "study_version": "study_recovery_mechanism_v1",
        "status": "built_variants_pending",
        "base_study": "study_recovery_confirm_v1",
        "sample_n": SAMPLE_N,
        "sample_seed": SAMPLE_SEED,
        "excerpt_tokens": EXCERPT_TOKENS,
        "subjects": allocation,
        "conditions": [
            "ORIGINAL_OPT_32",
            "PARAPHRASE_OPT_32",
            "MUTATED_OPT_32",
        ],
        "primary_hypothesis": "P-M > 0",
        "primary_test": "two-sided exact McNemar",
        "alpha": 0.05,
        "evaluator_model": str(MODEL),
        "prompt_sha256": {
            name: digest(PROMPTS / f"{name}.txt")
            for name in ("system", "initial", "completion")
        },
        "questions_sha256": digest(DEV / "mechanism_questions.jsonl"),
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
                "selected": len(rows),
                "subjects": allocation,
                "excerpt_tokens": {
                    "min": min(row["original_draft_excerpt_tokens"] for row in rows),
                    "max": max(row["original_draft_excerpt_tokens"] for row in rows),
                    "mean": round(
                        sum(row["original_draft_excerpt_tokens"] for row in rows)
                        / len(rows),
                        2,
                    ),
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
