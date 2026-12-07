from __future__ import annotations

import csv
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "study_recovery_mechanism_v1"
DEV = STUDY / "development"
CHECKS = STUDY / "checks"
QUESTIONS = DEV / "mechanism_questions.jsonl"
RAW = DEV / "variant_api_calls.jsonl"
OUT = DEV / "variants.jsonl"
VALIDATION = DEV / "variant_validation.csv"
MODEL = ROOT.parent.parent / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b"

MATH_PATTERNS = [
    r"\$\$(.*?)\$\$",
    r"\\\[(.*?)\\\]",
    r"\\\((.*?)\\\)",
    r"(?<!\$)\$(?!\$)(.*?)(?<!\$)\$(?!\$)",
]
REPLACEMENTS = [
    (r"\bWe\b", "One"),
    (r"\bwe\b", "one"),
    (r"\bLet\b", "Suppose"),
    (r"\bSince\b", "Because"),
    (r"\bTherefore\b", "Hence"),
    (r"\btherefore\b", "hence"),
    (r"\bThus\b", "Consequently"),
    (r"\bthus\b", "consequently"),
    (r"\bThen\b", "Next"),
    (r"\bthen\b", "next"),
    (r"\bcalculate\b", "compute"),
    (r"\bcompute\b", "calculate"),
    (r"\bfind\b", "determine"),
    (r"\bgives\b", "yields"),
    (r"\bshows\b", "demonstrates"),
    (r"\bconsider\b", "examine"),
    (r"\bobserve\b", "note"),
    (r"\bThis means\b", "Accordingly"),
    (r"\bIn other words\b", "Equivalently"),
    (r"\bStep\b", "Stage"),
    (r"\bstep\b", "stage"),
    (r"\bmust\b", "has to"),
    (r"\bcan\b", "may"),
]
MANUAL_MUTATION_OVERRIDES = {
    "paired_math_v2/algebra/20.json": {
        "before": "$m < 20$",
        "after": "$m \\le 20$",
        "why_changes_math": "Changing the strict upper bound on m to a non-strict bound alters which prime pairs are admissible.",
    },
    "paired_math_v2/counting_and_probability/184.json": {
        "before": 'The condition "at least two" means the group can contain exactly 2 top students or exactly 3 top students.',
        "after": 'The condition "at least three" means the group can contain exactly 3 top students.',
        "why_changes_math": "Changing the event from at least two top students to at least three changes the favorable-outcome definition.",
    },
    "paired_math_v2/counting_and_probability/215.json": {
        "before": "Bob's bag has 5 balls:",
        "after": "Bob's bag has 4 balls:",
        "why_changes_math": "Changing the stated number of balls in Bob's bag changes the probability model for the next draw.",
    },
    "paired_math_v2/intermediate_algebra/458.json": {
        "before": "14 p(8) = 0 \\implies p(8) = 0",
        "after": "14 p(8) = 14 \\implies p(8) = 1",
        "why_changes_math": "Changing the consequence from p(8)=0 to p(8)=1 removes the root at x=8.",
    },
    "paired_math_v2/intermediate_algebra/673.json": {
        "before": "12 \\ge 144^{1/2} = 12",
        "after": "11 \\ge 144^{1/2} = 12",
        "why_changes_math": "Changing the left-hand side makes the AM-GM comparison false instead of equality.",
    },
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def math_intervals(text: str) -> list[tuple[int, int]]:
    intervals = []
    for pattern in MATH_PATTERNS:
        for match in re.finditer(pattern, text, flags=re.S):
            if any(not (match.end() <= start or match.start() >= end) for start, end in intervals):
                continue
            intervals.append((match.start(), match.end()))
    return sorted(intervals)


def paraphrase_protected(text: str) -> tuple[str, int]:
    intervals = math_intervals(text)
    pieces = []
    cursor = 0
    for start, end in intervals:
        pieces.append((False, text[cursor:start]))
        pieces.append((True, text[start:end]))
        cursor = end
    pieces.append((False, text[cursor:]))
    replacement_count = 0
    output = []
    for protected, segment in pieces:
        if protected:
            output.append(segment)
            continue
        rewritten = segment
        for pattern, replacement in REPLACEMENTS:
            rewritten, count = re.subn(pattern, replacement, rewritten)
            replacement_count += count
        output.append(rewritten)
    return "".join(output).strip(), replacement_count


def extract_math_spans(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", text[start:end]).strip()
        for start, end in math_intervals(text)
    ]


def outside_numbers(text: str) -> list[str]:
    intervals = math_intervals(text)
    pieces = []
    cursor = 0
    for start, end in intervals:
        pieces.append(text[cursor:start])
        cursor = end
    pieces.append(text[cursor:])
    return re.findall(r"(?<![A-Za-z_])\d+(?:\.\d+)?", " ".join(pieces))


def select_mutation_attempt(rows: list[dict], question_id: str) -> dict | None:
    candidates = []
    for row in rows:
        if row["question_id"] != question_id or row["kind"] != "mutation":
            continue
        parsed = row.get("parsed")
        if not isinstance(parsed, dict):
            continue
        before = str(parsed.get("before") or "")
        after = str(parsed.get("after") or "")
        why = str(parsed.get("why_changes_math") or "")
        if before and after and before != after and why:
            candidates.append((row, before, after, why))
    return candidates[-1] if candidates else None


def main() -> None:
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    questions = read_jsonl(QUESTIONS)
    raw = read_jsonl(RAW)
    variants = []
    failures = []
    audit_rows = []
    for row in questions:
        qid = row["question_id"]
        original = row["original_draft_excerpt"]
        paraphrase, replacements = paraphrase_protected(original)
        paraphrase_math = extract_math_spans(paraphrase)
        original_math = extract_math_spans(original)
        numbers_equal = outside_numbers(original) == outside_numbers(paraphrase)
        ratio = (
            len(tokenizer.encode(paraphrase, add_special_tokens=False))
            / len(tokenizer.encode(original, add_special_tokens=False))
        )
        paraphrase_ok = (
            paraphrase_math == original_math
            and numbers_equal
            and 0.70 <= ratio <= 1.30
            and "final answer" not in paraphrase.lower()
            and paraphrase != original
            and replacements > 0
        )
        mutation_attempt = select_mutation_attempt(raw, qid)
        if qid in MANUAL_MUTATION_OVERRIDES:
            override = MANUAL_MUTATION_OVERRIDES[qid]
            record = {"question_id": qid, "try_index": "manual_override"}
            before = override["before"]
            after = override["after"]
            why = override["why_changes_math"]
        elif mutation_attempt is None:
            failures.append({"question_id": qid, "reason": "no mutation candidate"})
            continue
        else:
            record, before, after, why = mutation_attempt
        count = original.count(before)
        mutated = original.replace(before, after, 1) if count else ""
        mutation_ok = (
            count >= 1
            and bool(mutated)
            and "final answer" not in mutated.lower()
            and len(tokenizer.encode(mutated, add_special_tokens=False))
            / len(tokenizer.encode(original, add_special_tokens=False))
            <= 1.30
        )
        if not paraphrase_ok or not mutation_ok:
            failures.append(
                {
                    "question_id": qid,
                    "reason": "validation failed",
                    "paraphrase_ok": paraphrase_ok,
                    "paraphrase_replacements": replacements,
                    "paraphrase_ratio": round(ratio, 4),
                    "mutation_ok": mutation_ok,
                    "mutation_before_count": count,
                }
            )
            continue
        variants.append(
            {
                "question_id": qid,
                "subject": row["subject"],
                "question_text": row["question_text"],
                "reference_answer": row["reference_answer"],
                "candidates": row["candidates"],
                "correct_position": row["correct_position"],
                "original": original,
                "paraphrase": paraphrase,
                "mutated": mutated,
                "mutation_before": before,
                "mutation_after": after,
                "mutation_reason": why,
                "paraphrase_method": "protected_math_lexical_rewrite_v1",
                "paraphrase_replacements": replacements,
                "paraphrase_ratio": round(ratio, 4),
                "mutation_before_count": count,
                "mutation_api_question": record["question_id"],
                "mutation_api_attempt": record["try_index"],
            }
        )
        audit_rows.append(
            {
                "question_id": qid,
                "subject": row["subject"],
                "before": before,
                "after": after,
                "reason": why,
                "before_count": count,
                "paraphrase_replacements": replacements,
                "paraphrase_ratio": round(ratio, 4),
            }
        )
    OUT.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in variants),
        encoding="utf-8",
    )
    with VALIDATION.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(audit_rows[0].keys()) if audit_rows else ["question_id"],
        )
        writer.writeheader()
        writer.writerows(audit_rows)
    summary = {
        "requested": len(questions),
        "complete_pairs": len(variants),
        "failed_pairs": len(failures),
        "failures": failures,
        "paraphrase_method": "protected_math_lexical_rewrite_v1",
        "paraphrase_replacement_min": min(
            row["paraphrase_replacements"] for row in variants
        )
        if variants
        else 0,
        "paraphrase_ratio_min": min(row["paraphrase_ratio"] for row in variants)
        if variants
        else 0,
        "paraphrase_ratio_max": max(row["paraphrase_ratio"] for row in variants)
        if variants
        else 0,
    }
    (CHECKS / "variant_assembly_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
