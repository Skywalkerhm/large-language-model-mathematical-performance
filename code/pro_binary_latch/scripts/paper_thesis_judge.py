# -*- coding: utf-8 -*-
"""Decompose the v18 paper thesis into a binary question tree and have Fold-X
judge (a) whether the decomposition is sufficient and (b) which claims are
already experimentally verified versus which need supplementary experiments."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

from pbl.judgment_client import evaluate_questions

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

_CONTEXT_LINES = [
    "Thesis of the paper under review (defensive wording removed): an LLM's measured",
    "mathematical accuracy is a function of the answering process - what is presented, what text is",
    "generated and retained, and what output is required at submission - rather than a fixed property",
    "of the model alone. A failed first submission can still leave reusable information, and that",
    "information's value depends on what else is supplied and which part is retained.",
    "",
    "The claim decomposition under review consists of these nodes:",
    "C1_SUBMIT: the output instruction changes whether a valid final answer is delivered.",
    "C2_DRAFT: retaining the unfinished draft raises recovery accuracy.",
    "C3_CAND: supplying candidate answers raises recovery accuracy.",
    "C4_SUBADD: the draft and candidate effects are subadditive, not simply additive.",
    "C5_FULL_LEAD: retaining the full draft beats retaining only its leading excerpt.",
    "C6_TAIL_LEAD: a trailing excerpt beats a leading excerpt at similar average length.",
    "C7_TAIL_EQ_FULL: the trailing excerpt is statistically non-inferior to the full draft.",
    "G1_MULTI_MODEL: the effects hold across more than one model checkpoint.",
    "G2_GENERAL_COHORT: the effects hold beyond the initially-unsuccessful-submission cohort.",
    "G3_OPEN_ENDED: the effects hold for open-ended solving without candidate answers.",
    "G4_BUDGET: the effects hold beyond a 32-token brief protocol.",
    "G5_MECHANISM: the mechanism is isolated (content versus position versus length).",
    "G6_HUMAN: the automated draft classification has been independently human-reviewed.",
    "G7_POSITION: robustness to candidate answer order is established.",
    "",
    "Evidence ledger:",
    "1. SUBMISSION. 65 development problems, 32-token output cap. 'continue derivation' instruction:",
    "0 of 390 calls produced a valid final answer. 'single-line answer' instruction: 390 of 390",
    "format-valid, 389 parseable. So the output instruction changes whether any answer is delivered.",
    "2. DRAFT. 198 failed-submission problems, 2x2 factorial (draft x candidate visibility), same",
    "brief submission protocol. Accuracy: question alone 9.09%, question+draft 33.84%,",
    "question+candidates 46.46%, question+draft+candidates 59.60%. Draft gain with candidates fixed:",
    "+13.13 points, exact McNemar p=0.00041, significant after Holm correction.",
    "3. CANDIDATES. Candidate gain with draft fixed: +25.76 points, p=1.1e-11, significant.",
    "4. SUBADDITIVE. Accuracy-scale interaction -11.62 points, 95% CI [-19.19,-4.04], secondary-test",
    "p=0.00301: the two inputs help some of the same problems, so their gains are not additive.",
    "5. RETENTION. Same 198 problems, four material policies. Accuracy: full draft 59.60%, trailing",
    "excerpt 58.59%, leading excerpt 48.48%, no draft 46.46%. Trailing - leading = +10.10 points",
    "(Holm-adjusted p=0.027 across six comparisons). Full - leading = +11.11 points. Full - trailing",
    "= +1.01 points, not significant, and the paper states this is NOT an equivalence result.",
    "6. SCOPE LIMITS. One model checkpoint (Qwen3.5-4B). One cohort (initially unsuccessful",
    "submissions). A 32-token brief protocol only. Draft classification is automated, no independent",
    "human review. Trailing and leading excerpts differ in content as well as position, so no",
    "content-independent positional mechanism is isolated. Candidate answer order shows a descriptive",
    "first-position (primacy) effect but no order-robustness experiment was run.",
]
CONTEXT = "\n".join(_CONTEXT_LINES)

SUFFICIENCY_QUESTIONS = [
    {"id": "S1_COVER_SUBMIT", "type": "binary",
     "question": "Does the claim decomposition include a question about whether the output instruction changes whether a valid final answer is delivered?"},
    {"id": "S2_COVER_DRAFT", "type": "binary",
     "question": "Does it include the claim that retaining the unfinished draft raises recovery accuracy, with candidates held fixed?"},
    {"id": "S3_COVER_CAND", "type": "binary",
     "question": "Does it include the claim that supplying candidate answers raises recovery accuracy, with the draft held fixed?"},
    {"id": "S4_COVER_SUBADD", "type": "binary",
     "question": "Does it include the claim that the draft and candidate effects are subadditive rather than simply additive?"},
    {"id": "S5_COVER_RETENTION", "type": "binary",
     "question": "Does it include the claim that which part of the draft is retained (trailing versus leading) changes the benefit?"},
    {"id": "S6_COVER_MECH", "type": "binary",
     "question": "Does it include the open mechanism question of WHY the trailing excerpt helps more than the leading excerpt?"},
    {"id": "S7_COVER_SCOPE", "type": "binary",
     "question": "Does it include generalization questions (more than one model, beyond the failed-submission cohort, beyond the 32-token protocol)?"},
    {"id": "S8_SUFFICIENT", "type": "binary",
     "question": "Overall, is this decomposition sufficient to capture all testable claims of the thesis, with no major uncovered aspect?"},
]

VERIFY_QUESTIONS = [
    {"id": "C1_SUBMIT", "type": "binary",
     "question": "Is the claim 'the output instruction changes whether a valid final answer is delivered' already experimentally established by the paper's evidence, rather than needing a supplementary experiment?"},
    {"id": "C2_DRAFT", "type": "binary",
     "question": "Is the claim 'retaining the unfinished draft raises recovery accuracy' already experimentally established?"},
    {"id": "C3_CAND", "type": "binary",
     "question": "Is the claim 'supplying candidate answers raises recovery accuracy' already experimentally established?"},
    {"id": "C4_SUBADD", "type": "binary",
     "question": "Is the claim 'draft and candidate effects are subadditive' already experimentally established?"},
    {"id": "C5_FULL_LEAD", "type": "binary",
     "question": "Is the claim 'retaining the full draft beats retaining only its leading excerpt' already experimentally established?"},
    {"id": "C6_TAIL_LEAD", "type": "binary",
     "question": "Is the claim 'a trailing excerpt beats a leading excerpt at similar average length' already experimentally established?"},
    {"id": "C7_TAIL_EQ_FULL", "type": "binary",
     "question": "Is the claim 'the trailing excerpt is statistically non-inferior to the full draft' already experimentally established?"},
    {"id": "G1_MULTI_MODEL", "type": "binary",
     "question": "Is generalization to more than one model checkpoint already established, or does it still need a supplementary experiment?"},
    {"id": "G2_GENERAL_COHORT", "type": "binary",
     "question": "Is generalization beyond the initially-unsuccessful-submission cohort already established, or does it still need a supplementary experiment?"},
    {"id": "G3_OPEN_ENDED", "type": "binary",
     "question": "Is the effect established for open-ended solving without candidate answers, or does it still need a supplementary experiment?"},
    {"id": "G4_BUDGET", "type": "binary",
     "question": "Is the effect established beyond a 32-token brief protocol, or does it still need a supplementary experiment?"},
    {"id": "G5_MECHANISM", "type": "binary",
     "question": "Is the mechanism (content versus position versus length) already isolated, or does it still need a supplementary experiment?"},
    {"id": "G6_HUMAN", "type": "binary",
     "question": "Has the automated draft classification been independently human-reviewed, or does it still need human review?"},
    {"id": "G7_POSITION", "type": "binary",
     "question": "Is robustness to candidate answer order already established, or does it still need a supplementary experiment?"},
]


def _run(questions: list[dict], label: str) -> list[dict]:
    data, elapsed = evaluate_questions(CONTEXT, questions)
    results = {item["id"]: item for item in data.get("results", [])}
    rows = []
    for q in questions:
        r = results[q["id"]]
        probs = [float(v) for v in r.get("probabilities", [])]
        yes = float(r.get("yes_probability", probs[1] if len(probs) > 1 else 0.5))
        conf = max(yes, 1.0 - yes)
        margin = abs(2.0 * yes - 1.0)
        rows.append({
            "id": q["id"],
            "question": q["question"],
            "choice": "yes" if yes >= 0.5 else "no",
            "p_yes": round(yes, 4),
            "confidence": round(conf, 4),
            "margin": round(margin, 4),
            "state": "accept" if conf >= 0.65 and margin >= 0.12 else "verify",
        })
    print(f"[{label}] elapsed={elapsed:.2f}s")
    for row in rows:
        print(f"  {row['id']:16s} {row['choice']:3s} p_yes={row['p_yes']:.3f} "
              f"margin={row['margin']:.3f} [{row['state']}]")
    return rows


def main() -> None:
    sufficiency = _run(SUFFICIENCY_QUESTIONS, "sufficiency")
    verification = _run(VERIFY_QUESTIONS, "verification")
    out = {
        "study": "paper_thesis_v1",
        "context": CONTEXT,
        "sufficiency": sufficiency,
        "verification": verification,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "paper_thesis_judgment.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nsaved:", REPORTS / "paper_thesis_judgment.json")


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
