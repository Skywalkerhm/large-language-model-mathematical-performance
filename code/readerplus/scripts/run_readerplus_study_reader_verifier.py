from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import torch


os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

from readerplus import NativeGenerator, RationalePRMVerifier  # noqa: E402


DATA = (
    ROOT
    / "data"
    / "independent"
    / "olympiadbench"
    / "study_v1"
    / "DEV40_CANDIDATES.jsonl"
)
CHECKPOINT = (
    ROOT
    / "checkpoints"
    / "rationale_prm_v3_candidate_conditioned_4b.pt"
)
REPORTS = ROOT / "reports"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def candidate_cases(row: dict) -> list[dict]:
    standard = row["conditions"]["standard"]
    adversarial = row["conditions"]["adversarial"]
    gold_index = standard["gold_index"]
    gold = standard["candidates"][gold_index]
    ordinary = next(
        item
        for index, item in enumerate(standard["candidates"])
        if index != gold_index
    )
    near = next(
        item
        for index, item in enumerate(adversarial["candidates"])
        if index != adversarial["gold_index"]
    )
    return [
        {"case": "gold", "label": 1, "candidate": gold},
        {"case": "ordinary_wrong", "label": 0, "candidate": ordinary},
        {"case": "near_miss", "label": 0, "candidate": near},
    ]


def generate_rationale(generator: NativeGenerator, question: str, candidate: dict) -> dict:
    system = (
        "You are checking a single candidate answer. Produce at most 4 concise "
        "mathematical steps that test whether the candidate is correct. Do not "
        "state a final verdict."
    )
    prompt = (
        f"Problem:\n{question}\n\n"
        f"Candidate final answer: ${candidate['latex']}$\n\n"
        "Write the check steps only."
    )
    started = time.perf_counter()
    text = generator._generate_text(system, prompt, max_new_tokens=160, temperature=0.3)
    return {
        "rationale": text,
        "input_tokens": generator.last_input_tokens,
        "generated_tokens": generator.last_generated_tokens,
        "seconds": round(time.perf_counter() - started, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--tag", default="READER_VERIFIER_SMOKE")
    args = parser.parse_args()
    rows = read_jsonl(DATA)[: args.limit]

    generator = NativeGenerator(samples_per_order=1)
    verifier = RationalePRMVerifier(checkpoint=CHECKPOINT)
    records = []
    for row in rows:
        for case in candidate_cases(row):
            rationale = generate_rationale(
                generator, row["question"], case["candidate"]
            )
            score = verifier.score(
                row["question"],
                case["candidate"]["latex"],
                rationale["rationale"],
            )
            records.append(
                {
                    "id": row["id"],
                    "case": case["case"],
                    "label": case["label"],
                    "candidate": case["candidate"],
                    "score": round(score, 6),
                    "threshold_05_prediction": int(score >= 0.5),
                    **rationale,
                }
            )
            print(
                json.dumps(
                    {
                        "id": row["id"],
                        "case": case["case"],
                        "label": case["label"],
                        "score": round(score, 4),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )

    # AUC by rank of positive scores.
    positives = [record for record in records if record["label"] == 1]
    negatives = [record for record in records if record["label"] == 0]
    if positives and negatives:
        wins = 0
        for positive in positives:
            for negative in negatives:
                wins += int(positive["score"] > negative["score"])
                wins += 0.5 * int(positive["score"] == negative["score"])
        auc = wins / (len(positives) * len(negatives))
    else:
        auc = None

    threshold = 0.5
    summary = {
        "count": len(rows),
        "records": len(records),
        "auc": round(auc, 4) if auc is not None else None,
        "threshold_05": {
            "gold_acceptance": sum(
                int(record["threshold_05_prediction"])
                for record in records
                if record["label"] == 1
            )
            / max(1, sum(1 for record in records if record["label"] == 1)),
            "wrong_rejection": sum(
                int(not record["threshold_05_prediction"])
                for record in records
                if record["label"] == 0
            )
            / max(1, sum(1 for record in records if record["label"] == 0)),
        },
    }
    output = {
        "date": "2026-10-27",
        "task": "Reader candidate-conditioned verification",
        "checkpoint": str(CHECKPOINT.relative_to(ROOT)).replace("\\", "/"),
        "summary": summary,
        "records": records,
        "threshold": threshold,
    }
    out = REPORTS / f"READERPLUS_STUDY_V1_{args.tag}.json"
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
