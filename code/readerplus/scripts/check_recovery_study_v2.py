from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

V2 = ROOT / "study_recovery_core_v2"
DEV = V2 / "development"
PROMPTS = V2 / "prompts"
CHECKS = V2 / "checks"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"

CORE = [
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


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def render(template: str, q: dict, material: str, options: str) -> str:
    return (
        template.replace("{question_text}", q["question_text"])
        .replace("{material_text}", material)
        .replace("{options_text}", options)
    )


def main() -> None:
    from transformers import AutoTokenizer

    questions = {row["question_id"]: row for row in read_jsonl(DEV / "questions.jsonl")}
    candidates = {row["question_id"]: row for row in read_jsonl(DEV / "candidates.jsonl")}
    drafts = {
        row["question_id"]: row["raw_generated_text"]
        for row in read_jsonl(DEV / "initial_runs.jsonl")
    }
    controls = {
        row["question_id"]: row for row in read_jsonl(DEV / "control_texts.jsonl")
    }
    schedule = list(csv.DictReader((DEV / "run_schedule.csv").open(encoding="utf-8")))
    core = [row for row in schedule if row["condition_id"] in CORE]

    assert len(questions) == len(candidates) == len(drafts) == len(controls) == 65
    assert len(core) == 650
    assert set(questions) == set(candidates) == set(drafts) == set(controls)

    per_question = Counter(row["question_id"] for row in core)
    assert all(count == 10 for count in per_question.values())
    assert set(per_question) == set(questions)

    template = (PROMPTS / "completion.txt").read_text(encoding="utf-8")
    system_prompt = (PROMPTS / "system.txt").read_text(encoding="utf-8")
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    rendered = {}
    rendered_by_key = {}
    request_lengths = []
    condition_counts = Counter()

    for row in core:
        qid = row["question_id"]
        if row["material_type"] == "draft":
            material = drafts[qid]
        elif row["material_type"] == "empty":
            material = ""
        elif row["material_type"] == "control":
            material = controls[qid]["control_text"]
        else:
            raise AssertionError(row["material_type"])
        options = ""
        if row["options"] == "1":
            options = "\n".join(
                f"{index + 1}. {value}"
                for index, value in enumerate(candidates[qid]["candidates"])
            )
        prompt = render(template, questions[qid], material, options)
        if "gold_index" in prompt or "correct_position" in prompt:
            raise AssertionError(f"label leakage in {qid} {row['condition_id']}")
        encoded = tokenizer.apply_chat_template(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors=None,
            enable_thinking=False,
        )
        input_ids = encoded["input_ids"] if hasattr(encoded, "keys") else encoded
        input_tokens = len(input_ids)
        total = input_tokens + 512
        if total > 262144:
            raise AssertionError(f"context overflow for {qid}: {total}")
        key = (
            qid,
            row["material_type"],
            int(row["options"]),
            int(row["max_new_tokens"]),
        )
        rendered[key] = prompt
        stripped_key = key[:3]
        rendered_by_key[stripped_key] = prompt
        request_lengths.append(
            {
                "question_id": qid,
                "condition_id": row["condition_id"],
                "input_tokens": input_tokens,
                "max_new_tokens": int(row["max_new_tokens"]),
                "input_plus_512": total,
            }
        )
        condition_counts[row["condition_id"]] += 1

    for qid in questions:
        for material_type, options in (
            ("draft", 0),
            ("draft", 1),
            ("empty", 0),
            ("empty", 1),
        ):
            low = rendered[(qid, material_type, options, 32)]
            high = rendered[(qid, material_type, options, 512)]
            if low != high:
                raise AssertionError(
                    f"32/512 prompt mismatch for {qid} {material_type} options={options}"
                )

    files = [
        V2 / "manifest.yaml",
        V2 / "analysis_plan.yaml",
        PROMPTS / "system.txt",
        PROMPTS / "initial.txt",
        PROMPTS / "completion.txt",
        DEV / "questions.jsonl",
        DEV / "candidates.jsonl",
        DEV / "initial_runs.jsonl",
        DEV / "trigger_manifest.jsonl",
        DEV / "control_texts.jsonl",
        DEV / "run_schedule.csv",
        CHECKS / "smoke_questions.json",
        CHECKS / "smoke_schedule.csv",
    ]
    result = {
        "status": "pass",
        "counts": {
            "questions": len(questions),
            "core_schedule_rows": len(core),
            "diagnostic_schedule_rows": len(schedule) - len(core),
            "condition_counts": dict(condition_counts),
        },
        "checks": {
            "one_question_key_per_row": True,
            "no_label_leakage": True,
            "prompt_32_equals_prompt_512": True,
            "context_with_512_fits": True,
        },
        "max_input_tokens": max(row["input_tokens"] for row in request_lengths),
        "max_input_plus_512": max(row["input_plus_512"] for row in request_lengths),
        "sha256": {
            str(path.relative_to(V2)): digest(path)
            for path in files
        },
    }
    (CHECKS / "preflight.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (CHECKS / "length_check.json").write_text(
        json.dumps(
            {
                "summary": {
                    "n": len(request_lengths),
                    "max_input_tokens": result["max_input_tokens"],
                    "max_input_plus_512": result["max_input_plus_512"],
                    "pass": True,
                },
                "rows": request_lengths,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
