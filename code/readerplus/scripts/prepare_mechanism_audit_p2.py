from __future__ import annotations

import csv
import hashlib
import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "mechanism_audit_v2"
MATERIALS = AUDIT / "materials"
RAW = AUDIT / "raw"
CHECKS = AUDIT / "checks"
MECH = ROOT / "study_recovery_mechanism_v1"
CONFIRM = ROOT / "study_recovery_confirm_v1"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
SEED = 2026110305

CONDITIONS = [
    ("O600_OPT_32", "o600"),
    ("EMPTY_OPT_32", "empty"),
    ("OFULL_OPT_32", "ofull"),
]


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main() -> None:
    for directory in (MATERIALS, RAW, CHECKS):
        directory.mkdir(parents=True, exist_ok=True)
    variants = {
        row["question_id"]: row
        for row in read_jsonl(MECH / "development" / "variants.jsonl")
    }
    full_drafts = {
        row["question_id"]: row["raw_generated_text"]
        for row in read_jsonl(CONFIRM / "development" / "initial_runs.jsonl")
    }
    questions = {
        row["question_id"]: row
        for row in read_jsonl(CONFIRM / "development" / "questions.jsonl")
    }
    if len(variants) != 60:
        raise ValueError("expected 60 mechanism variants")
    materials = []
    for qid, row in variants.items():
        if qid not in full_drafts or qid not in questions:
            raise KeyError(qid)
        materials.append(
            {
                "question_id": qid,
                "subject": row["subject"],
                "question_text": row["question_text"],
                "reference_answer": row["reference_answer"],
                "candidates": row["candidates"],
                "correct_position": row["correct_position"],
                "o600": row["original"],
                "empty": "",
                "ofull": full_drafts[qid],
                "o600_sha256": hashlib.sha256(row["original"].encode("utf-8")).hexdigest(),
                "ofull_sha256": hashlib.sha256(full_drafts[qid].encode("utf-8")).hexdigest(),
                "o600_equals_ofull": row["original"] == full_drafts[qid],
            }
        )
    (MATERIALS / "p2_materials.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in materials),
        encoding="utf-8",
    )
    smoke_ids = sorted(
        [row["question_id"] for row in materials],
        key=lambda qid: hashlib.sha256(
            f"{SEED}|{qid}".encode("utf-8")
        ).hexdigest(),
    )[:10]
    smoke_set = set(smoke_ids)
    rng = random.Random(SEED)
    full = []
    smoke = []
    for question_order, row in enumerate(materials):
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
        raise ValueError(f"unexpected schedule: {len(full)} / {len(smoke)}")
    (MATERIALS / "p2_schedule_full.csv").write_text(
        "", encoding="utf-8"
    )
    with (MATERIALS / "p2_schedule_full.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(full[0].keys()))
        writer.writeheader()
        writer.writerows(full)
    (CHECKS / "p2_smoke_schedule.csv").write_text("", encoding="utf-8")
    with (CHECKS / "p2_smoke_schedule.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(smoke[0].keys()))
        writer.writeheader()
        writer.writerows(smoke)
    (CHECKS / "p2_smoke_questions.json").write_text(
        json.dumps(
            {
                "seed": SEED,
                "questions": smoke_ids,
                "selection_rule": "ascending SHA256(seed|question_id) from 60",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    prompt_hash = {
        name: digest(AUDIT / "prompts" / f"{name}.txt")
        for name in ("system", "initial", "completion")
    }
    manifest = {
        "study_version": "mechanism_audit_v2",
        "phase": "P2",
        "status": "p2_materials_ready",
        "seed": SEED,
        "materials": 60,
        "conditions": [condition for condition, _ in CONDITIONS],
        "o600_equals_ofull_count": sum(
            row["o600_equals_ofull"] for row in materials
        ),
        "prompt_sha256": prompt_hash,
        "model_path": str(MODEL),
        "model_hash": digest(MODEL / "model.safetensors.index.json"),
        "tokenizer_hash": digest(MODEL / "tokenizer.json"),
        "chat_template_hash": digest(MODEL / "chat_template.jinja"),
        "materials_sha256": digest(MATERIALS / "p2_materials.jsonl"),
        "full_schedule_sha256": digest(MATERIALS / "p2_schedule_full.csv"),
        "smoke_schedule_sha256": digest(CHECKS / "p2_smoke_schedule.csv"),
    }
    (AUDIT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                **manifest,
                "p2_runs": len(full),
                "smoke_runs": len(smoke),
                "smoke_questions": smoke_ids,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
