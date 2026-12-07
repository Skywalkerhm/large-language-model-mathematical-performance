from __future__ import annotations

import json
from pathlib import Path

from transformers import AutoTokenizer


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"
STUDY = ROOT / "study_recovery_core_v1"
DEV = STUDY / "development"
PROMPTS = STUDY / "prompts"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> None:
    tok = AutoTokenizer.from_pretrained(str(MODEL), trust_remote_code=True)
    template = (PROMPTS / "completion.txt").read_text(encoding="utf-8")
    questions = {r["question_id"]: r for r in read_jsonl(DEV / "questions.jsonl")}
    candidates = {r["question_id"]: r for r in read_jsonl(DEV / "candidates.jsonl")}
    controls = {r["question_id"]: r for r in read_jsonl(DEV / "control_texts.jsonl")}
    runs = read_jsonl(DEV / "initial_runs.jsonl")

    rows = []
    for r in runs:
        qid = r["question_id"]
        q = questions[qid]["question_text"]
        opts = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(candidates[qid]["candidates"]))
        draft = r["raw_generated_text"]
        ctrl = controls[qid]["control_text"]

        def render(material: str, options: str) -> str:
            return template.replace("{question_text}", q).replace(
                "{material_text}", material
            ).replace("{options_text}", options)

        d_opt = len(tok.encode(render(draft, opts), add_special_tokens=False))
        d_noopt = len(tok.encode(render(draft, ""), add_special_tokens=False))
        c_opt = len(tok.encode(render(ctrl, opts), add_special_tokens=False))
        c_noopt = len(tok.encode(render(ctrl, ""), add_special_tokens=False))

        # position offsets: index of options block / final instruction in token space
        rows.append({
            "question_id": qid,
            "material_tokens_draft": controls[qid]["draft_tokens"],
            "material_tokens_control": controls[qid]["control_tokens"],
            "material_diff": abs(controls[qid]["draft_tokens"] - controls[qid]["control_tokens"]),
            "request_diff_with_options": abs(d_opt - c_opt),
            "request_diff_without_options": abs(d_noopt - c_noopt),
        })

    summary = {
        "n": len(rows),
        "max_material_diff": max(x["material_diff"] for x in rows),
        "max_request_diff_with_options": max(x["request_diff_with_options"] for x in rows),
        "max_request_diff_without_options": max(x["request_diff_without_options"] for x in rows),
        "pass": all(
            x["material_diff"] <= 2
            and x["request_diff_with_options"] <= 2
            and x["request_diff_without_options"] <= 2
            for x in rows
        ),
    }
    (STUDY / "checks" / "length_check.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
