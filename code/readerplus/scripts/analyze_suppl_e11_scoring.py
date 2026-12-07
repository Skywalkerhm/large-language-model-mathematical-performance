# -*- coding: utf-8 -*-
"""E11: audit whether the scoring rule accepts equivalent notation variants of the gold answer."""
from __future__ import annotations

import io
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus")
sys.path.insert(0, str(ROOT / "scripts"))
from recovery_v2_scoring import score_final_answer  # noqa: E402

OUT = ROOT / "study_supplementary" / "e11"


def rj(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def variants(gold: str):
    out = []
    g = gold.strip()
    out.append(g)
    f = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", g)
    out.append(f)
    out.append(g.replace("$", "").replace(" ", ""))
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)\s*", g)
    if m:
        try:
            v = float(m.group(1)) / float(m.group(2))
            out.append(f"{v:.6g}")
        except ZeroDivisionError:
            pass
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*", g)
    if m:
        try:
            frac = Fraction(float(m.group(1))).limit_denominator(1000)
            if frac.denominator != 1:
                out.append(f"{frac.numerator}/{frac.denominator}")
        except (ValueError, OverflowError):
            pass
    seen, uniq = set(), []
    for v in out:
        if v and v not in seen:
            seen.add(v)
            uniq.append(v)
    return uniq


def main():
    questions = rj(ROOT / "study_recovery_confirm_v1" / "development" / "questions.jsonl")
    per_question = []
    total_variants = 0
    total_accepted = 0
    misses = []
    for q in questions:
        gold = q["reference_answer"]
        vs = variants(gold)
        accepted = 0
        for v in vs:
            total_variants += 1
            sc = score_final_answer(f"Final answer: {v}", gold)
            if sc["correct"]:
                accepted += 1
            else:
                misses.append({"question_id": q["question_id"], "gold": gold, "variant": v})
        total_accepted += accepted
        per_question.append({"question_id": q["question_id"], "gold": gold,
                             "n_variants": len(vs), "accepted": accepted})
    out = {
        "n_questions": len(questions),
        "total_variants": total_variants,
        "accepted": total_accepted,
        "false_negative_rate": round((total_variants - total_accepted) / total_variants, 4) if total_variants else None,
        "questions_with_all_variants_accepted": sum(1 for r in per_question if r["accepted"] == r["n_variants"]),
        "misses": misses[:50],
        "per_question": per_question,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e11_scoring.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n_questions", "total_variants", "accepted",
                    "false_negative_rate", "questions_with_all_variants_accepted")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
