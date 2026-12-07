from __future__ import annotations

import csv
import hashlib
import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study_recovery_mechanism_v1"
DEV = STUDY / "development"
CHECKS = STUDY / "checks"
SCHEDULE = DEV / "schedule_full.csv"
SMOKE_SCHEDULE = CHECKS / "smoke_schedule.csv"
SMOKE_SEED = 2026110304

CONDITIONS = [
    ("ORIGINAL_OPT_32", "original"),
    ("PARAPHRASE_OPT_32", "paraphrase"),
    ("MUTATED_OPT_32", "mutated"),
]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    rows = read_jsonl(DEV / "variants.jsonl")
    if len(rows) != 60:
        raise ValueError(f"expected 60 complete variants, got {len(rows)}")
    if any(not row["mutation_before"] or not row["mutation_after"] for row in rows):
        raise ValueError("mutation fields missing")
    if any("final answer" in row[kind].lower() for row in rows for kind in ("original", "paraphrase", "mutated")):
        raise ValueError("variant leaked a final answer")
    smoke_ids = sorted(
        [row["question_id"] for row in rows],
        key=lambda qid: hashlib.sha256(
            f"{SMOKE_SEED}|{qid}".encode("utf-8")
        ).hexdigest(),
    )[:10]
    smoke_set = set(smoke_ids)
    rng = random.Random(2026110305)
    full = []
    smoke = []
    for question_order, row in enumerate(rows):
        conditions = CONDITIONS[:]
        rng.shuffle(conditions)
        for run_order, (condition_id, material_key) in enumerate(conditions):
            record = {
                "question_id": row["question_id"],
                "subject": row["subject"],
                "condition_id": condition_id,
                "material_key": material_key,
                "max_new_tokens": 32,
                "run_order": run_order,
                "question_order": question_order,
            }
            full.append(record)
            if row["question_id"] in smoke_set:
                smoke.append(record)
    if len(full) != 180 or len(smoke) != 30:
        raise ValueError(f"unexpected schedule sizes: full={len(full)} smoke={len(smoke)}")
    with SCHEDULE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(full[0].keys()))
        writer.writeheader()
        writer.writerows(full)
    with SMOKE_SCHEDULE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(smoke[0].keys()))
        writer.writeheader()
        writer.writerows(smoke)
    (CHECKS / "smoke_questions.json").write_text(
        json.dumps(
            {
                "seed": SMOKE_SEED,
                "questions": smoke_ids,
                "selection_rule": "ascending SHA256(seed|question_id) from 60",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (CHECKS / "construction_audit.md").write_text(
        """# 机制变体构造审计

- 样本：60 道确认主队列题，按学科分层并固定种子抽取。
- 等义改写：保护所有数学表达式与题外数值，只替换自然语言词句；数学序列逐字一致。
- 局部改错：每条只替换一个原草稿中的精确子串；5 条自动候选经人工复核后改用更清晰的手工局部改错。
- 所有变体均不包含 `Final answer`。
- 每条改错的原因、before、after 保存于 `development/variant_validation.csv`。
- DeepSeek 只用于构造局部改错候选，不参与 4B 评测。
""",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "variants": len(rows),
                "full_schedule": len(full),
                "smoke_schedule": len(smoke),
                "smoke_questions": smoke_ids,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
