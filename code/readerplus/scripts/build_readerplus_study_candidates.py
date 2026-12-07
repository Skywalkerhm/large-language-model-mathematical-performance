from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import sympy as sp


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))

from readerplus.open_math import (  # noqa: E402
    ParsedMathAnswer,
    answers_equivalent,
    parse_math_answer,
)


DATA = ROOT / "data" / "independent" / "olympiadbench" / "study_v1"
DEV = DATA / "DEV40.jsonl"
OUT = DATA / "DEV40_CANDIDATES.jsonl"
MANIFEST = DATA / "DEV40_CANDIDATES_MANIFEST.json"
TRAIN_CANDIDATES = (
    SEMSTATE / "data" / "normalized" / "math_answer_reader_v1.jsonl"
)
SEED = "20261027-candidates-v1"


SUBJECT_MAP = {
    "algebra": "algebra",
    "combinatorics": "combinatorics",
    "geometry": "geometry",
    "number_theory": "number_theory",
    "counting_and_probability": "combinatorics",
    "intermediate_algebra": "algebra",
    "prealgebra": "algebra",
    "precalculus": "algebra",
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def answer_from_raw(raw: str) -> ParsedMathAnswer | None:
    return parse_math_answer(f"Final answer: \\boxed{{{raw}}}")


def answer_from_canonical(canonical: str) -> ParsedMathAnswer | None:
    try:
        value = sp.sympify(canonical)
    except (TypeError, ValueError, sp.SympifyError):
        return None
    if isinstance(value, sp.FiniteSet):
        if len(value) != 1:
            return None
        value = next(iter(value))
    if not isinstance(value, sp.Basic):
        return None
    try:
        value = sp.simplify(value)
    except (TypeError, ValueError, NotImplementedError):
        return None
    return ParsedMathAnswer(
        raw=canonical,
        latex=sp.latex(value),
        canonical=sp.srepr(value),
        value=value,
        parse_method="train_candidate",
    )


def answer_kind(answer: ParsedMathAnswer) -> str:
    value = answer.value
    if isinstance(value, sp.Expr) and value.is_number:
        return "numeric"
    if isinstance(value, sp.Expr) and len(value.free_symbols) == 1:
        return "symbolic"
    return "other"


def distinct(
    answer: ParsedMathAnswer,
    existing: list[ParsedMathAnswer],
) -> bool:
    return all(not answers_equivalent(answer, item) for item in existing)


def near_miss_values(answer: ParsedMathAnswer) -> list[tuple[ParsedMathAnswer, str]]:
    value = answer.value
    if not isinstance(value, sp.Expr):
        return []
    candidates = [
        (value + 1, "plus_one"),
        (value - 1, "minus_one"),
        (-value, "sign_flip"),
        (value * 2, "double"),
        (value / 2, "half"),
    ]
    if value != 0:
        candidates.append((1 / value, "reciprocal"))
    candidates.append((value**2, "square"))
    result = []
    for transformed, label in candidates:
        try:
            transformed = sp.simplify(transformed)
        except (TypeError, ValueError, NotImplementedError):
            continue
        if not isinstance(transformed, sp.Basic):
            continue
        if isinstance(transformed, sp.Expr) and (
            transformed.has(sp.zoo)
            or transformed.has(sp.nan)
            or transformed.has(sp.oo)
            or transformed.has(-sp.oo)
        ):
            continue
        parsed = ParsedMathAnswer(
            raw=sp.sstr(transformed),
            latex=sp.latex(transformed),
            canonical=sp.srepr(transformed),
            value=transformed,
            parse_method="near_miss",
        )
        if distinct(parsed, [answer]):
            result.append((parsed, label))
    return result


def candidate_record(
    answer: ParsedMathAnswer, source: str, kind: str
) -> dict:
    return {
        "latex": answer.latex,
        "canonical": answer.canonical,
        "source": source,
        "kind": kind,
    }


def main() -> None:
    dev_rows = read_jsonl(DEV)
    train_rows = read_jsonl(TRAIN_CANDIDATES)
    pools = defaultdict(list)
    seen_pool = set()
    for row in train_rows:
        subject = SUBJECT_MAP.get(row.get("subject"), "other")
        for canonical in row.get("candidate_canonical") or []:
            key = (subject, canonical)
            if key in seen_pool:
                continue
            seen_pool.add(key)
            answer = answer_from_canonical(canonical)
            if answer is None:
                continue
            pools[(subject, answer_kind(answer))].append(answer)

    output = []
    rejected = Counter()
    distractor_counts = Counter()
    for row in dev_rows:
        gold_candidates = [
            answer_from_raw(raw) for raw in row.get("final_answers") or []
        ]
        if len(gold_candidates) != 1 or gold_candidates[0] is None:
            rejected["unsupported_gold"] += 1
            continue
        gold = gold_candidates[0]
        gold_roundtrip = parse_math_answer(
            f"Final answer: \\boxed{{{gold.latex}}}"
        )
        if gold_roundtrip is None or not answers_equivalent(
            gold_roundtrip, gold
        ):
            rejected["gold_latex_roundtrip_mismatch"] += 1
            continue
        subject = row["subject"]
        kind = answer_kind(gold)
        pool = pools.get((subject, kind), []) + pools.get(("algebra", kind), [])
        pool = [
            answer
            for answer in pool
            if distinct(answer, [gold])
        ]
        pool.sort(
            key=lambda answer: (
                abs(len(answer.latex) - len(gold.latex)),
                hashlib.sha256(
                    f"{SEED}:{row['id']}:{answer.canonical}".encode("utf-8")
                ).hexdigest(),
            )
        )
        nearby = pool[: min(120, len(pool))]
        rng = random.Random(
            int(
                hashlib.sha256(f"{SEED}:{row['id']}".encode("utf-8")).hexdigest()[
                    :16
                ],
                16,
            )
        )
        near_misses = near_miss_values(gold)
        if len(near_misses) < 3:
            rejected["insufficient_near_miss_distractors"] += 1
            continue
        near_misses = rng.sample(near_misses, 3)
        if len(nearby) >= 3:
            ordinary = rng.sample(nearby, 3)
        else:
            # Rare symbolic items have no matching numeric training candidate
            # pool. Keep the question using distinct expression perturbations
            # and record the fallback rather than silently dropping the item.
            ordinary = [value for value, _ in near_misses]
            rejected["ordinary_distractor_fallback"] += 1

        standard_values = [gold, *ordinary]
        adversarial_values = [gold, *[value for value, _ in near_misses]]
        no_answer_values = [
            value for value, _ in near_misses
        ] + [ordinary[0]]

        def make_options(values: list[ParsedMathAnswer], gold_index: int | None):
            indexed = list(enumerate(values))
            rng.shuffle(indexed)
            labels = []
            for _, value in indexed:
                if gold_index is not None and value is values[gold_index]:
                    labels.append(
                        candidate_record(value, "gold_injected", "gold")
                    )
                else:
                    labels.append(
                        candidate_record(value, "frozen_distractor", "distractor")
                    )
            new_gold_index = next(
                (
                    i
                    for i, (original, _) in enumerate(indexed)
                    if gold_index is not None and original == gold_index
                ),
                None,
            )
            return indexed, labels, new_gold_index

        # Standard: gold + ordinary distractors.
        standard_entries = [(gold, "gold")] + [
            (value, "ordinary") for value in ordinary
        ]
        adversarial_entries = [(gold, "gold")] + [
            (value, label) for value, label in near_misses
        ]
        no_answer_entries = [
            (value, label) for value, label in near_misses
        ] + [(ordinary[0], "ordinary")]

        def shuffle_condition(entries):
            rng.shuffle(entries)
            options = []
            gold_index = None
            for option_index, (answer, label) in enumerate(entries):
                options.append(
                    candidate_record(
                        answer,
                        "gold_injected" if label == "gold" else "frozen_distractor",
                        label,
                    )
                )
                if label == "gold":
                    gold_index = option_index
            return {
                "candidates": options,
                "gold_index": gold_index,
                "has_correct_option": gold_index is not None,
            }

        standard = shuffle_condition(standard_entries)
        adversarial = shuffle_condition(adversarial_entries)
        no_answer = shuffle_condition(no_answer_entries)
        no_answer["candidates"].append(
            {
                "latex": "None of the above",
                "canonical": "NoneOfTheAbove",
                "source": "meta_option",
                "kind": "none_of_above",
            }
        )
        no_answer["correct_choice_index"] = len(no_answer["candidates"]) - 1
        no_answer["answer_instruction"] = (
            "Select the correct option, or the final `None of the above` "
            "option if none of the four mathematical candidates is correct."
        )

        for item in standard["candidates"] + adversarial["candidates"]:
            distractor_counts[item["kind"]] += 1
        output.append(
            {
                "id": row["id"],
                "source_id": row["source_id"],
                "subject": subject,
                "question": row["question"],
                "gold_answers": row["final_answers"],
                "conditions": {
                    "standard": standard,
                    "adversarial": adversarial,
                    "no_answer": no_answer,
                },
            }
        )

    expected_output = len(dev_rows) - sum(rejected.values())
    if len(output) != expected_output:
        raise RuntimeError(
            f"candidate build mismatch: {len(output)} != {expected_output}"
        )
    for record in output:
        for condition in ("standard", "adversarial"):
            options = record["conditions"][condition]["candidates"]
            if len(options) != 4:
                raise RuntimeError("standard/adversarial must have four options")
            canonical = [item["canonical"] for item in options]
            if len(set(canonical)) != 4:
                raise RuntimeError("duplicate canonical option")
        no_answer = record["conditions"]["no_answer"]
        if len(no_answer["candidates"]) != 5:
            raise RuntimeError("no-answer condition must have five choices")
        if len({item["canonical"] for item in no_answer["candidates"]}) != 5:
            raise RuntimeError("duplicate no-answer candidate")
        for item in no_answer["candidates"][:4]:
            if item["kind"] == "gold":
                raise RuntimeError("correct answer leaked into no-answer condition")

    OUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in output),
        encoding="utf-8",
    )
    manifest = {
        "date": "2026-10-27",
        "seed": SEED,
        "input": str(DEV.relative_to(ROOT)).replace("\\", "/"),
        "input_sha256": sha256(DEV),
        "output": str(OUT.relative_to(ROOT)).replace("\\", "/"),
        "output_sha256": sha256(OUT),
        "count": len(output),
        "conditions": ["standard", "adversarial", "no_answer"],
        "ordinary_pool": str(TRAIN_CANDIDATES.relative_to(WORKSPACE)).replace(
            "\\", "/"
        ),
        "ordinary_pool_role": (
            "Training-only answer values. Current question gold is used only "
            "for injected correct option and equivalence checks."
        ),
        "near_miss_types": [
            "plus_one",
            "minus_one",
            "sign_flip",
            "double",
            "half",
            "reciprocal",
            "square",
        ],
        "distractor_counts": dict(sorted(distractor_counts.items())),
        "rejected": dict(rejected),
        "checks": {
            "all_standard_four_unique": True,
            "all_adversarial_four_unique": True,
            "no_answer_has_four_wrong_plus_meta": True,
        },
    }
    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
