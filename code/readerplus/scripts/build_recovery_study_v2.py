from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "study_recovery_core_v1"
V2 = ROOT / "study_recovery_core_v2"
DEV = V2 / "development"
PROMPTS = V2 / "prompts"
CHECKS = V2 / "checks"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
SMOKE_SEED = "2026103105"

COPY_FILES = [
    "questions.jsonl",
    "candidates.jsonl",
    "initial_runs.jsonl",
    "trigger_manifest.jsonl",
    "control_texts.jsonl",
    "run_schedule.csv",
]

CONDITIONS = [
    "DRAFT_OPT_32",
    "DRAFT_NOOPT_32",
    "EMPTY_OPT_32",
    "EMPTY_NOOPT_32",
    "TEXT_OPT_32",
    "TEXT_NOOPT_32",
    "DRAFT_OPT_512",
    "DRAFT_NOOPT_512",
    "EMPTY_OPT_512",
    "EMPTY_NOOPT_512",
]

COMPLETION_PROMPT = """请根据题目和可用材料确定最终答案。
题目：
{question_text}
材料：
{material_text}
候选答案：
{options_text}
只输出一行：Final answer: <数学值>
不要输出解释、推导、步骤或其他文字。
"""


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    if not V1.is_dir():
        raise FileNotFoundError(V1)
    if V2.exists():
        raise FileExistsError(f"{V2} already exists; refusing to overwrite frozen data")

    for directory in (V2, DEV, PROMPTS, CHECKS, DEV / "tables"):
        directory.mkdir(parents=True, exist_ok=True)

    for name in COPY_FILES:
        source = V1 / "development" / name
        target = DEV / name
        if not source.is_file():
            raise FileNotFoundError(source)
        shutil.copy2(source, target)

    shutil.copy2(V1 / "prompts" / "system.txt", PROMPTS / "system.txt")
    shutil.copy2(V1 / "prompts" / "initial.txt", PROMPTS / "initial.txt")
    (PROMPTS / "completion.txt").write_text(COMPLETION_PROMPT, encoding="utf-8")

    questions = read_jsonl(DEV / "questions.jsonl")
    candidates = read_jsonl(DEV / "candidates.jsonl")
    initial_runs = read_jsonl(DEV / "initial_runs.jsonl")
    triggers = read_jsonl(DEV / "trigger_manifest.jsonl")
    controls = read_jsonl(DEV / "control_texts.jsonl")
    schedule = list(csv.DictReader((DEV / "run_schedule.csv").open(encoding="utf-8")))

    counts = {
        "questions": len(questions),
        "candidates": len(candidates),
        "initial_runs": len(initial_runs),
        "triggers": len(triggers),
        "controls": len(controls),
        "schedule_rows": len(schedule),
    }
    if counts != {
        "questions": 65,
        "candidates": 65,
        "initial_runs": 65,
        "triggers": 65,
        "controls": 65,
        "schedule_rows": 715,
    }:
        raise ValueError(f"unexpected v1 source counts: {counts}")

    trigger_ids = sorted(row["question_id"] for row in triggers)
    smoke_ids = sorted(
        trigger_ids,
        key=lambda qid: hashlib.sha256(f"{SMOKE_SEED}|{qid}".encode("utf-8")).hexdigest(),
    )[:10]
    smoke_set = set(smoke_ids)
    smoke_schedule = [
        row
        for row in schedule
        if row["question_id"] in smoke_set and row["condition_id"] in CONDITIONS
    ]
    if len(smoke_schedule) != 100:
        raise ValueError(f"smoke schedule must have 100 rows, got {len(smoke_schedule)}")
    smoke_schedule.sort(
        key=lambda row: (smoke_ids.index(row["question_id"]), int(row["run_order"]))
    )

    with (CHECKS / "smoke_schedule.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(schedule[0].keys()))
        writer.writeheader()
        writer.writerows(smoke_schedule)

    smoke_questions = [
        {
            "rank": rank,
            "question_id": qid,
            "rank_sha256": hashlib.sha256(
                f"{SMOKE_SEED}|{qid}".encode("utf-8")
            ).hexdigest(),
        }
        for rank, qid in enumerate(smoke_ids, 1)
    ]
    write_json(
        CHECKS / "smoke_questions.json",
        {"seed": SMOKE_SEED, "selection_rule": "ascending SHA256(seed|question_id)", "questions": smoke_questions},
    )

    draft_review = []
    for row in initial_runs:
        draft_review.append(
            {
                "question_id": row["question_id"],
                "has_explicit_final": 0,
                "trigger_reason": "no_valid_final",
                "generated_tokens": row["generated_tokens"],
                "technical_status": row["technical_status"],
            }
        )
    with (DEV / "draft_review.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(draft_review[0].keys()))
        writer.writeheader()
        writer.writerows(draft_review)

    analysis_plan = """version: v2
prompt_version: v2-terse-final-answer
core_family:
  - G32=A-C
  - Delta32=A-B
  - I32=(A-B)-(C-D)
length_family:
  - A-E
  - E-C
  - (E-F)-(C-D)
  - (A-B)-(E-F)
budget_family:
  - G32-G512=(A32-C32)-(A512-C512)
  - Delta32-Delta512=(A32-B32)-(A512-B512)
  - I32-I512
long_budget_family:
  - G512=A512-C512
  - Delta512=A512-B512
  - I512
binary_test: exact McNemar
interaction_test: paired t-test on per-question differences
interval: paired percentile bootstrap, 10000 reps, seed 2026103104
alpha_correction: Holm within each predeclared family
"""
    (V2 / "analysis_plan.yaml").write_text(analysis_plan, encoding="utf-8")

    manifest = {
        "study_version": "study_recovery_core_v2",
        "prompt_version": "v2-terse-final-answer",
        "source_study": "study_recovery_core_v1",
        "source_policy": "copy questions, candidates, initial drafts, triggers and controls only",
        "model_path_or_id": str(MODEL),
        "model_revision_hash": digest(MODEL / "model.safetensors.index.json"),
        "tokenizer_revision_hash": digest(MODEL / "tokenizer.json"),
        "chat_template_hash": digest(MODEL / "chat_template.jinja"),
        "reasoning_mode": "enable_thinking=false",
        "context_limit": 262144,
        "decoding": {
            "do_sample": False,
            "num_beams": 1,
            "repetition_penalty": 1.0,
        },
        "seeds": {
            "candidates": 2026103101,
            "run_order": 2026103102,
            "control_text": 2026103103,
            "bootstrap": 2026103104,
            "smoke": 2026103105,
        },
        "conditions": CONDITIONS + ["DIAG_OPTIONS_ONLY_32"],
        "prompt_sha256": {
            name: digest(PROMPTS / f"{name}.txt")
            for name in ("system", "initial", "completion")
        },
        "data_sha256": {
            str(path.relative_to(V2)): digest(path)
            for path in (
                DEV / "questions.jsonl",
                DEV / "candidates.jsonl",
                DEV / "initial_runs.jsonl",
                DEV / "trigger_manifest.jsonl",
                DEV / "control_texts.jsonl",
                DEV / "run_schedule.csv",
            )
        },
        "freeze_timestamp": "2026-11-03",
        "status": "built_not_run",
    }
    (V2 / "manifest.yaml").write_text(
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
                "study_dir": str(V2),
                "counts": counts,
                "smoke_questions": smoke_ids,
                "smoke_schedule_rows": len(smoke_schedule),
                "completion_prompt_sha256": manifest["prompt_sha256"]["completion"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
