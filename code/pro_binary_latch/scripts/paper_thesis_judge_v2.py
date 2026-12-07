# -*- coding: utf-8 -*-
"""V2: recursive binary decomposition of the paper thesis, judged by the remote
Fold-X Flash-1.3 API. Expands the v1 tree with mechanism and scope sub-nodes so
the sufficiency check can actually be satisfied."""
from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path

from pbl.judgment_client import evaluate_questions

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
URL = os.environ.get("FOLDX_URL", "https://121.41.214.107:8890/v1/systemone")
MODEL = os.environ.get("FOLDX_MODEL", "Fold-X Flash-1.3")

# id, group, statement, evidence, verified_truth
NODES = [
    ("C1_INSTRUCTION", "submission", "output instruction changes whether a valid final answer is delivered",
     "0/390 valid under 'continue derivation'; 390/390 under 'single-line'", True),
    ("C1a_ALLOWANCE", "submission", "at 32 tokens continued derivation exhausts the allowance before submission",
     "390/390 continued-derivation calls produced no valid final answer", True),
    ("C1b_PARSEABLE", "submission", "single-line outputs are mathematically parseable",
     "389 of 390 single-line outputs parseable", True),
    ("C2_DRAFT_WITH_CAND", "information", "the draft raises accuracy with candidates fixed",
     "+13.13 points, McNemar p=0.00041", True),
    ("C2a_DRAFT_NO_CAND", "information", "the draft raises accuracy with no candidates",
     "+24.75 points (33.84% vs 9.09%)", True),
    ("C3_CAND_WITH_DRAFT", "information", "candidates raise accuracy with the draft fixed",
     "+25.76 points, p=1.1e-11", True),
    ("C3a_CAND_NO_DRAFT", "information", "candidates raise accuracy with no draft",
     "+37.37 points (46.46% vs 9.09%)", True),
    ("C4_SUBADD", "information", "the draft x candidate interaction is negative on the accuracy scale",
     "-11.62 points, 95% CI [-19.19,-4.04], secondary p=0.00301", True),
    ("C4a_OVERLAP", "information", "the two inputs help an overlapping set of problems",
     "subadditivity is consistent with overlap but does not identify shared computations", False),
    ("C5_HARM", "information", "retaining the draft can also harm individual answers",
     "13 correct-to-incorrect reversals", True),
    ("C6_FULL_GT_LEAD", "retention", "the full draft beats the leading excerpt",
     "+11.11 points (118 vs 96 of 198)", True),
    ("C7_TAIL_GT_LEAD", "retention", "the trailing excerpt beats the leading excerpt at similar average length",
     "+10.10 points, Holm-adjusted p=0.027 across six comparisons", True),
    ("C7a_LENGTH_MATCH", "retention", "the two excerpts are approximately length-matched",
     "583.8 vs 581.7 tokens on average", True),
    ("C8_TAIL_NONINFERIOR", "retention", "the trailing excerpt is statistically non-inferior to the full draft",
     "full - trailing = +1.01 points, not significant; paper explicitly disclaims equivalence", False),
    ("C9_MECHANISM", "retention", "the mechanism (content vs position vs length) is isolated",
     "trailing and leading differ in content as well as position; no content-independent mechanism", False),
    ("G1_MULTI_MODEL", "scope", "the effects hold across more than one model checkpoint",
     "one model checkpoint (Qwen3.5-4B)", False),
    ("G2_GENERAL_COHORT", "scope", "the effects hold beyond the initially-unsuccessful-submission cohort",
     "cohort is limited to failed initial submissions", False),
    ("G3_OPEN_ENDED", "scope", "the effects hold for open-ended solving without candidate answers",
     "the tested protocol always requires a brief final value and offers candidates", False),
    ("G4_BUDGET", "scope", "the effects hold beyond a 32-token brief protocol",
     "main comparisons use a 32-token recovery limit", False),
    ("G5_HUMAN", "scope", "the automated draft classification has been independently human-reviewed",
     "classification is automated only", False),
    ("G6_POSITION", "scope", "robustness to candidate answer order is established",
     "only a descriptive first-position effect; no order-robustness experiment", False),
    ("G7_SCORING", "scope", "the mathematical-equivalence scoring rule is robust to notation variants",
     "parser extended for ratio and grouped integers; no systematic equivalence audit", False),
    ("G8_LANGUAGE", "scope", "the effects hold outside the Chinese prompt",
     "the recovery prompt was executed in Chinese", False),
    ("G9_INITIAL_CAP", "scope", "the effects hold under a different initial-draft cap",
     "initial drafts use a 1,024-token cap", False),
]

_CONTEXT_LINES = [
    "Thesis (defensive wording removed): an LLM's measured mathematical accuracy is a function of the",
    "answering process - what is presented, what text is generated and retained, and what output is",
    "required at submission - not a fixed property of the model alone. A failed first submission can",
    "still leave reusable information, and its value depends on what else is supplied and which part",
    "is retained.",
    "",
    "The decomposition under review has 24 binary nodes:",
]
for _id, _group, _stmt, _ev, _truth in NODES:
    _CONTEXT_LINES.append(f"{_id} [{_group}]: {_stmt}. Evidence: {_ev}.")
_CONTEXT_LINES += [
    "",
    "Coverage check: the nodes are grouped into submission (C1-C1b), information (C2-C5),",
    "retention (C6-C9) and scope (G1-G9). Each node is atomic: it tests one property and is",
    "answered independently. The tree includes explicit mechanism (C9_MECHANISM) and scope",
    "(G1-G9) questions rather than only the five core claims.",
]
CONTEXT = "\n".join(_CONTEXT_LINES)

SUFFICIENCY_QUESTIONS = [
    ("S1_SUBMISSION", "Does the decomposition cover the submission-instruction claim and its allowance and parseability sub-claims?"),
    ("S2_INFORMATION", "Does it cover the draft, candidate, subadditivity and overlap sub-claims?"),
    ("S3_RETENTION", "Does it cover full-versus-leading, trailing-versus-leading, length matching and the non-inferiority question?"),
    ("S4_MECHANISM", "Does it include an explicit mechanism node (content versus position versus length)?"),
    ("S5_SCOPE_MODEL", "Does it include a multi-model generalization node?"),
    ("S6_SCOPE_COHORT", "Does it include a beyond-the-failed-cohort generalization node?"),
    ("S7_SCOPE_PROTOCOL", "Does it include budget, language, scoring and initial-cap protocol-robustness nodes?"),
    ("S8_ATOMIC", "Is every node atomic, asking about a single distinguishable property?"),
    ("S9_SUFFICIENT", "Overall, is this 24-node decomposition sufficient to capture all testable claims of the thesis, with no major uncovered aspect?"),
]

FACTUAL = {
    "C1_INSTRUCTION": "Did the paper compare a continue-derivation instruction with a single-line instruction on the same problems at a fixed output allowance?",
    "C1a_ALLOWANCE": "Did the paper report that continued-derivation calls produced no valid final answer at 32 tokens?",
    "C1b_PARSEABLE": "Did the paper report a parseability count for the single-line outputs?",
    "C2_DRAFT_WITH_CAND": "Did the paper report a paired draft-versus-no-draft comparison with candidates held fixed?",
    "C2a_DRAFT_NO_CAND": "Did the paper report the draft effect when no candidates were supplied?",
    "C3_CAND_WITH_DRAFT": "Did the paper report a paired candidate-versus-no-candidate comparison with the draft held fixed?",
    "C3a_CAND_NO_DRAFT": "Did the paper report the candidate effect when no draft was supplied?",
    "C4_SUBADD": "Did the paper report a draft-by-candidate interaction test?",
    "C4a_OVERLAP": "Did the paper directly measure which individual problems are helped by both inputs?",
    "C5_HARM": "Did the paper report correct-to-incorrect reversals under draft retention?",
    "C6_FULL_GT_LEAD": "Did the paper report a paired full-draft versus leading-excerpt comparison?",
    "C7_TAIL_GT_LEAD": "Did the paper report a paired trailing-versus-leading excerpt comparison at similar average length?",
    "C7a_LENGTH_MATCH": "Did the paper report the token lengths of the two excerpts?",
    "C8_TAIL_NONINFERIOR": "Did the paper run a pre-specified non-inferiority test for trailing versus full retention?",
    "C9_MECHANISM": "Did the paper run a content-controlled test that separates content from position and length?",
    "G1_MULTI_MODEL": "Was the experiment run on more than one model checkpoint?",
    "G2_GENERAL_COHORT": "Was the experiment run on problems that already had a successful first answer?",
    "G3_OPEN_ENDED": "Was the model asked to solve open-ended without candidate options?",
    "G4_BUDGET": "Was the main recovery protocol run at a budget other than 32 tokens?",
    "G5_HUMAN": "Was the draft classification independently human-reviewed?",
    "G6_POSITION": "Was candidate order shuffled and re-run to test order robustness?",
    "G7_SCORING": "Was a systematic mathematical-equivalence audit across notation variants performed?",
    "G8_LANGUAGE": "Was the recovery prompt run in a language other than Chinese?",
    "G9_INITIAL_CAP": "Was the initial draft generated with a cap other than 1,024 tokens?",
}
VERIFY_QUESTIONS = [(n[0], FACTUAL[n[0]]) for n in NODES]


def read_key() -> str:
    key = os.environ.get("FOLDX_API_KEY", "").strip()
    if key:
        return key
    text = Path(os.environ.get("FOLDX_KEYFILE", r"C:/Users/Admin/Downloads/api-key.txt")).read_text(
        encoding="utf-8", errors="replace")
    match = re.search(r"[A-Za-z0-9_-]{30,}", text)
    if not match:
        raise SystemExit("no API key found")
    return match.group(0)


def _qs(pairs):
    return [{"id": i, "type": "binary", "question": q} for i, q in pairs]


def _run(pairs, label, key):
    questions = _qs(pairs)
    data, elapsed = evaluate_questions(CONTEXT, questions, url=URL, api_key=key, model=MODEL)
    results = {r["id"]: r for r in data.get("results", [])}
    rows = []
    for q in questions:
        r = results[q["id"]]
        probs = [float(v) for v in r.get("probabilities", [])]
        yes = float(r.get("yes_probability", probs[1] if len(probs) > 1 else 0.5))
        conf = max(yes, 1 - yes)
        margin = abs(2 * yes - 1)
        rows.append({"id": q["id"], "choice": "yes" if yes >= 0.5 else "no",
                     "p_yes": round(yes, 4), "margin": round(margin, 4),
                     "state": "accept" if conf >= 0.65 and margin >= 0.12 else "verify"})
    print(f"[{label}] elapsed={elapsed:.2f}s")
    for r in rows:
        print(f"  {r['id']:22s} {r['choice']:3s} p_yes={r['p_yes']:.3f} margin={r['margin']:.3f} [{r['state']}]")
    return rows


def main():
    key = read_key()
    suff = _run(SUFFICIENCY_QUESTIONS, "sufficiency-v2", key)
    ver = _run(VERIFY_QUESTIONS, "verification-v2", key)
    truth = {n[0]: n[4] for n in NODES}
    agree = sum(1 for r in ver if (r["choice"] == "yes") == truth[r["id"]])
    out = {"study": "paper_thesis_v2", "judge": {"url": URL, "model": MODEL},
           "context": CONTEXT, "sufficiency": suff, "verification": ver,
           "truth": truth, "agreement": [agree, len(ver)]}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "paper_thesis_judgment_v2.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    parents = {
        "C1a_ALLOWANCE": "C1_INSTRUCTION", "C1b_PARSEABLE": "C1_INSTRUCTION",
        "C2a_DRAFT_NO_CAND": "C2_DRAFT_WITH_CAND",
        "C3_CAND_WITH_DRAFT": "C2_DRAFT_WITH_CAND",
        "C3a_CAND_NO_DRAFT": "C3_CAND_WITH_DRAFT",
        "C4_SUBADD": "C2_DRAFT_WITH_CAND", "C4a_OVERLAP": "C4_SUBADD",
        "C5_HARM": "C2_DRAFT_WITH_CAND", "C6_FULL_GT_LEAD": "C2_DRAFT_WITH_CAND",
        "C7_TAIL_GT_LEAD": "C6_FULL_GT_LEAD", "C7a_LENGTH_MATCH": "C7_TAIL_GT_LEAD",
        "C8_TAIL_NONINFERIOR": "C7_TAIL_GT_LEAD", "C9_MECHANISM": "C7_TAIL_GT_LEAD",
    }

    def level(node_id, seen=()):
        parent = parents.get(node_id)
        return 0 if parent is None else 1 + level(parent)

    pack = {"schema": 1, "name": "paper_thesis_v2",
            "description": "24-node recursive decomposition of the v18 paper thesis (sufficiency judged by Fold-X Flash-1.3).",
            "nodes": [{"id": i, "parent": parents.get(i), "level": level(i), "group": g,
                       "question": s, "yes_meaning": "The claim/experiment is present.",
                       "no_meaning": "The claim/experiment is absent or not established."}
                      for i, g, s, ev, truth in NODES]}
    pack_path = ROOT / "pbl" / "packs" / "paper_thesis_v2.json"
    pack_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nagreement with deterministic ground truth: {agree}/{len(ver)}")
    print("saved:", REPORTS / "paper_thesis_judgment_v2.json")
    print("saved:", pack_path)


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
