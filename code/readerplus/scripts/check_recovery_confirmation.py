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

STUDY = ROOT / "study_recovery_confirm_v1"
DEV = STUDY / "development"
PROMPTS = STUDY / "prompts"
CHECKS = STUDY / "checks"
V2 = ROOT / "study_recovery_core_v2"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"

CONDITIONS = {
    "DRAFT_OPT_32",
    "DRAFT_NOOPT_32",
    "EMPTY_OPT_32",
    "EMPTY_NOOPT_32",
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def render(template: str, question: str, material: str, options: str) -> str:
    return (
        template.replace("{question_text}", question)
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
    classification = {
        row["question_id"]: row
        for row in csv.DictReader(
            (DEV / "draft_classification.csv").open(encoding="utf-8")
        )
    }
    primary = list(csv.DictReader((DEV / "schedule_primary.csv").open(encoding="utf-8")))
    sensitivity = list(
        csv.DictReader((DEV / "schedule_sensitivity.csv").open(encoding="utf-8"))
    )
    smoke = list(csv.DictReader((CHECKS / "smoke_schedule.csv").open(encoding="utf-8")))
    development_ids = {
        row["question_id"]
        for row in read_jsonl(V2 / "development" / "questions.jsonl")
    }
    if set(questions) & development_ids:
        raise AssertionError("confirmation questions overlap development questions")
    if len(questions) != len(candidates) == len(drafts) == len(classification) == 201:
        raise AssertionError("expected 201 strict-trigger rows")
    class_counts = Counter(row["draft_class"] for row in classification.values())
    if class_counts != Counter(
        {"intermediate_only_truncated": 198, "explicit_conclusion_unparsed": 3}
    ):
        raise AssertionError(f"unexpected class counts: {class_counts}")
    if len(primary) != 792 or len(sensitivity) != 12 or len(smoke) != 40:
        raise AssertionError("unexpected schedule sizes")

    template = (PROMPTS / "completion.txt").read_text(encoding="utf-8")
    system = (PROMPTS / "system.txt").read_text(encoding="utf-8")
    if template != (V2 / "prompts" / "completion.txt").read_text(encoding="utf-8"):
        raise AssertionError("completion prompt differs from v2")
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    lengths = []
    per_question = defaultdict(Counter)
    for set_name, rows in (("primary", primary), ("sensitivity", sensitivity)):
        for row in rows:
            qid = row["question_id"]
            material = drafts[qid] if row["material_type"] == "draft" else ""
            options = ""
            if row["options"] == "1":
                options = "\n".join(
                    f"{index + 1}. {value}"
                    for index, value in enumerate(candidates[qid]["candidates"])
                )
            user = render(template, questions[qid]["question_text"], material, options)
            if "gold_index" in user or "correct_position" in user:
                raise AssertionError(f"label leakage: {qid}")
            encoded = tokenizer.apply_chat_template(
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                tokenize=True,
                add_generation_prompt=True,
                return_tensors=None,
                enable_thinking=False,
            )
            input_ids = encoded["input_ids"] if hasattr(encoded, "keys") else encoded
            input_tokens = len(input_ids)
            if input_tokens + 32 > 262144:
                raise AssertionError(f"context overflow: {qid}")
            lengths.append(
                {
                    "set": set_name,
                    "question_id": qid,
                    "condition_id": row["condition_id"],
                    "input_tokens": input_tokens,
                }
            )
            per_question[qid][set_name] += 1
    if not all(
        counts["primary"] == 4
        for qid, counts in per_question.items()
        if classification[qid]["draft_class"] == "intermediate_only_truncated"
    ):
        raise AssertionError("primary question does not have exactly four conditions")
    if not all(
        counts["sensitivity"] == 4
        for qid, counts in per_question.items()
        if classification[qid]["draft_class"] == "explicit_conclusion_unparsed"
    ):
        raise AssertionError("sensitivity question does not have exactly four conditions")
    if any(row["max_new_tokens"] != "32" for row in primary + sensitivity):
        raise AssertionError("confirmation study must use 32-token conditions only")

    files = [
        STUDY / "PREREGISTRATION_CN.md",
        STUDY / "manifest.yaml",
        PROMPTS / "system.txt",
        PROMPTS / "initial.txt",
        PROMPTS / "completion.txt",
        DEV / "questions.jsonl",
        DEV / "candidates.jsonl",
        DEV / "initial_runs.jsonl",
        DEV / "draft_classification.csv",
        DEV / "schedule_primary.csv",
        DEV / "schedule_sensitivity.csv",
        CHECKS / "smoke_schedule.csv",
    ]
    result = {
        "status": "pass",
        "counts": {
            "strict_triggers": len(questions),
            "primary_questions": class_counts["intermediate_only_truncated"],
            "sensitivity_questions": class_counts["explicit_conclusion_unparsed"],
            "primary_runs": len(primary),
            "sensitivity_runs": len(sensitivity),
            "smoke_runs": len(smoke),
        },
        "checks": {
            "development_overlap_zero": True,
            "four_conditions_only": True,
            "32_tokens_only": True,
            "completion_prompt_matches_v2": True,
            "no_label_leakage": True,
            "context_fits": True,
        },
        "max_input_tokens": max(row["input_tokens"] for row in lengths),
        "sha256": {str(path.relative_to(STUDY)): digest(path) for path in files},
    }
    (CHECKS / "preflight.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (CHECKS / "length_check.json").write_text(
        json.dumps(
            {
                "summary": {
                    "n": len(lengths),
                    "max_input_tokens": result["max_input_tokens"],
                    "pass": True,
                },
                "rows": lengths,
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
