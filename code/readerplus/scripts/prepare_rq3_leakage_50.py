from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import sympy as sp


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "paired_math_v2"
DEV200 = DATA / "DEV200.jsonl"
PILOT20 = DATA / "PILOT20.jsonl"
OUT_DIR = DATA / "rq3_leakage"

SUBJECT_ALLOCATION = {
    "algebra": 12,
    "counting_and_probability": 6,
    "geometry": 5,
    "intermediate_algebra": 8,
    "number_theory": 6,
    "prealgebra": 10,
    "precalculus": 3,
}

def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def gold_value(row: dict) -> sp.Basic:
    return sp.sympify(row["candidate_canonical"][row["gold_index"]])


def _clean_latex(value: sp.Basic) -> str:
    return sp.latex(value)


def _dedupe(values: list[sp.Basic], gold: sp.Basic, target: int) -> list[sp.Basic]:
    out: list[sp.Basic] = []
    seen = {gold}
    for value in values:
        if value is None or value in seen:
            continue
        if not isinstance(value, sp.Basic):
            continue
        if value.free_symbols or value.is_number is not True:
            continue
        if not value.is_real:
            continue
        try:
            if value == gold or sp.simplify(value - gold) == 0:
                continue
        except (TypeError, ValueError, NotImplementedError):
            pass
        if value not in seen:
            seen.add(value)
            out.append(value)
        if len(out) >= target:
            break
    return out


def near_wrong_pool(value: sp.Basic, count: int = 3) -> list[sp.Basic]:
    """Generate plausible near-wrong values that are numerically close to gold."""
    pool: list[sp.Basic] = []
    if value.is_Integer:
        n = int(value)
        pool = [sp.Integer(n + 1), sp.Integer(n - 1), sp.Integer(n + 2),
                sp.Integer(n - 2), sp.Integer(n + 10), sp.Integer(n - 10),
                sp.Integer(n * 2), sp.Integer(n * 2 + 1),
                sp.Integer(-n) if n != 0 else sp.Integer(n + 5),
                sp.Integer(n // 2) if n % 2 == 0 else sp.Integer(n + 3)]
    elif value.is_Rational:
        p, q = value.p, value.q
        pool = [
            sp.Rational(p + 1, q), sp.Rational(p - 1, q),
            sp.Rational(p, q + 1), sp.Rational(p, q - 1) if q > 1 else sp.Rational(p, q + 2),
            sp.Rational(p + q, q), sp.Rational(p, q * 2),
            sp.Rational(q, p) if p != 0 else sp.Rational(1, q),
            sp.Rational(p + 1, q + 1),
        ]
    elif value.is_Float:
        f = float(value)
        pool = [sp.Float(f + 1), sp.Float(f - 1), sp.Float(f + 0.5),
                sp.Float(f - 0.5), sp.Float(f + 10), sp.Float(f - 10), sp.Float(f * 2)]
    else:
        # Structural perturbation of integer coefficients for sqrt/pi-style answers.
        coeffs = [a for a in value.free_symbols] if False else []
        ints = [a for a in value.atoms(sp.Integer) if a != 0 and a not in (-1, 1)]
        perturbed: list[sp.Basic] = []
        for target in ints[:8]:
            for delta in (1, -1):
                candidate = value.subs(target, target + delta)
                if candidate != value:
                    perturbed.append(sp.simplify(candidate))
        # Numeric near-miss fallback keeps candidates as close reals.
        try:
            nv = float(sp.N(value, 20))
        except (TypeError, ValueError):
            nv = None
        if nv is not None:
            for shift in (0.5, -0.5, 1.0, -1.0, 2.0):
                perturbed.append(sp.Float(nv + shift, 12))
        pool = perturbed
    return _dedupe(pool, value, count)


def materialize_near_wrong(row: dict) -> dict:
    gold = gold_value(row)
    distractors = near_wrong_pool(gold, 3)
    if len(distractors) < 3:
        raise RuntimeError(f"insufficient near-wrong distractors for {row['id']}")
    new = dict(row)
    new["candidates"] = list(row["candidates"])
    new["candidate_canonical"] = list(row["candidate_canonical"])
    positions = [i for i in range(4) if i != row["gold_index"]]
    for position, distractor in zip(positions, distractors):
        new["candidates"][position] = sp.latex(distractor)
        new["candidate_canonical"][position] = sp.srepr(distractor)
    new["distractor_mode"] = "near_wrong"
    return new


def mask_numbers(question: str) -> str:
    """Replace every digit run with [NUM]; preserves structure, removes values.

    A model that genuinely solves will not be able to recover the exact gold
    answer from a number-free stem; one that memorized the answer may still emit
    it. So ``answers_equivalent(masked_output, gold)`` is a memorization signal.
    """
    return re.sub(r"\d+(?:\.\d+)?", "[NUM]", question)


def materialize_leakage(row: dict) -> dict:
    new = dict(row)
    new["question_original"] = row["question"]
    new["question_masked"] = mask_numbers(row["question"])
    new["question"] = new["question_masked"]
    new["probe"] = "leakage_number_masking"
    return new


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", default=str(DEV200))
    parser.add_argument("--pilot", default=str(PILOT20))
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    parser.add_argument("--seed", default="20261028-rq3-leakage")
    args = parser.parse_args()

    dev = read_jsonl(Path(args.dev))
    pilot_ids = {row["id"] for row in read_jsonl(Path(args.pilot))}
    fresh = [row for row in dev if row["id"] not in pilot_ids]
    by_subject = defaultdict(list)
    for row in fresh:
        by_subject[row["subject"]].append(row)

    selected: list[dict] = []
    rng = random.Random(args.seed)
    for subject, count in SUBJECT_ALLOCATION.items():
        pool = sorted(
            by_subject[subject],
            key=lambda row: hashlib.sha256(
                f"{args.seed}:{row['id']}".encode("utf-8")
            ).hexdigest(),
        )
        if len(pool) < count:
            raise RuntimeError(f"not enough fresh rows for {subject}: {len(pool)} < {count}")
        selected.extend(pool[:count])
    selected.sort(key=lambda row: row["id"])

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    base_rows = selected
    near_wrong_rows = [materialize_near_wrong(row) for row in selected]
    leakage_rows = [materialize_leakage(row) for row in selected]

    base_path = out_dir / "RQ3_50.jsonl"
    nearmiss_path = out_dir / "RQ3_50_nearmiss.jsonl"
    leakage_path = out_dir / "RQ3_50_leakage.jsonl"
    manifest_path = out_dir / "RQ3_50_MANIFEST.json"

    base_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in base_rows),
        encoding="utf-8",
    )
    nearmiss_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in near_wrong_rows),
        encoding="utf-8",
    )
    leakage_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in leakage_rows),
        encoding="utf-8",
    )

    def digest(path: Path) -> str:
        return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()

    manifest = {
        "date": "2026-10-28",
        "seed": args.seed,
        "count": len(selected),
        "subject_counts": dict(
            sorted(Counter(row["subject"] for row in selected).items())
        ),
        "files": {
            "base": {"path": str(base_path.relative_to(ROOT)).replace("\\", "/"),
                      "sha256": digest(base_path),
                      "distractor_mode": "random_same_style"},
            "nearmiss": {"path": str(nearmiss_path.relative_to(ROOT)).replace("\\", "/"),
                         "sha256": digest(nearmiss_path),
                         "distractor_mode": "near_wrong"},
            "leakage": {"path": str(leakage_path.relative_to(ROOT)).replace("\\", "/"),
                        "sha256": digest(leakage_path),
                        "probe": "number-masking memorization"},
        },
        "endpoints": {
            "rq1": "B_reason_strict(base) - A_strict(original)",
            "rq2": "C_reader_v3(base) - B_direct(base)",
            "rq3_candidate": "B_reason_strict(nearmiss) - B_reason_strict(base)",
            "leakage": "P(gold answer emitted | numbers masked) -> memorization signal",
        },
        "note": "Near-wrong distractors are symbolically perturbed values close to gold. "
                "Leakage probe masks every digit run with [NUM]. A genuine solver "
                "cannot recover the exact gold value from a number-free stem, so an "
                "emitted gold answer is treated as a memorization signal.",
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"wrote {base_path}")
    print(f"wrote {nearmiss_path}")
    print(f"wrote {leakage_path}")


if __name__ == "__main__":
    main()
