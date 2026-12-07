from __future__ import annotations

import re
import sys
from pathlib import Path

import sympy as sp


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent / "semstate_math_lab"))

from readerplus.open_math import (  # noqa: E402
    ParsedMathAnswer,
    _split_top_level_commas,
    answers_equivalent,
    extract_final_answer,
    parse_math_answer,
)


UNIT_SUFFIXES = {
    "minute",
    "minutes",
    "hour",
    "hours",
    "second",
    "seconds",
    "day",
    "days",
    "week",
    "weeks",
    "year",
    "years",
    "cm",
    "centimeter",
    "centimeters",
    "m",
    "meter",
    "meters",
    "km",
    "kilometer",
    "kilometers",
    "inch",
    "inches",
    "foot",
    "feet",
    "degree",
    "degrees",
    "radian",
    "radians",
    "unit",
    "units",
    "square",
    "cubic",
    "pa",
    "kpa",
    "mpa",
}


def _make_tuple_answer(
    body: str,
    values: list[sp.Basic],
    parse_method: str,
) -> ParsedMathAnswer:
    value = sp.Tuple(*values)
    return ParsedMathAnswer(
        raw=body,
        latex=sp.latex(value),
        canonical=sp.srepr(value),
        value=value,
        parse_method=parse_method,
    )


def _parse_tuple_body(body: str) -> ParsedMathAnswer | None:
    parts = _split_top_level_commas(body)
    if len(parts) <= 1:
        return None
    parsed_parts = []
    for part in parts:
        parsed = parse_math_answer(f"Final answer: {part}")
        if parsed is None:
            return None
        parsed_parts.append(parsed.value)
    return _make_tuple_answer(
        body,
        parsed_parts,
        "v2_top_level_comma_tuple",
    )


def _parse_ratio_body(body: str) -> ParsedMathAnswer | None:
    match = re.fullmatch(r"\s*(.+?)\s*:\s*(.+?)\s*", body, flags=re.S)
    if not match:
        return None
    parsed_parts = []
    for part in match.groups():
        parsed = parse_math_answer(f"Final answer: {part.strip()}")
        if parsed is None:
            return None
        parsed_parts.append(parsed.value)
    return _make_tuple_answer(body, parsed_parts, "v2_ratio_pair")


def _parse_grouped_integer(body: str) -> ParsedMathAnswer | None:
    compact = (
        body.replace("\\!", "")
        .replace("\\,", "")
        .replace(" ", "")
        .strip()
    )
    if not re.fullmatch(r"\d{1,3}(?:,\d{3})+", compact):
        return None
    return parse_math_answer(f"Final answer: {compact.replace(',', '')}")


def _strip_plain_unit(body: str, gold: ParsedMathAnswer | None) -> str | None:
    if gold is None or not getattr(gold.value, "is_number", False):
        return None
    match = re.fullmatch(
        r"\s*(.+?)\s+(\\text\{[^{}]+\}|[A-Za-z]+)\s*",
        body,
        flags=re.S,
    )
    if not match:
        return None
    candidate, unit = match.group(1).strip(), match.group(2)
    if unit.startswith(r"\text{"):
        unit = unit[6:-1].strip()
    if unit.lower() not in UNIT_SUFFIXES:
        return None
    return candidate


def parse_math_answer_v2(
    text: str,
    gold: ParsedMathAnswer | None = None,
) -> ParsedMathAnswer | None:
    parsed = parse_math_answer(text)
    if parsed is not None:
        return parsed
    body = extract_final_answer(text)
    if body is None or not body.strip():
        return None
    body = body.strip()
    parsed = _parse_grouped_integer(body)
    if parsed is not None:
        return parsed
    parsed = _parse_ratio_body(body)
    if parsed is not None:
        return parsed
    parsed = _parse_tuple_body(body)
    if parsed is not None:
        return parsed
    stripped = _strip_plain_unit(body, gold)
    if stripped:
        return parse_math_answer(f"Final answer: {stripped}")
    return None


def score_final_answer(
    text: str,
    reference_answer: str,
) -> dict:
    gold = parse_math_answer_v2(
        f"Final answer: \\boxed{{{reference_answer}}}"
    )
    if gold is None:
        raise ValueError(f"gold answer does not parse: {reference_answer!r}")
    prediction = parse_math_answer_v2(text, gold=gold)
    correct = bool(
        prediction is not None and answers_equivalent(prediction, gold)
    )
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    answer_line_only = bool(
        len(lines) == 1 and lines[0].startswith("Final answer:")
    )
    final_answer_text = lines[0].split(":", 1)[1].strip() if answer_line_only else ""
    return {
        "prediction": prediction,
        "correct": correct,
        "answer_line_only": answer_line_only,
        "final_answer_text": final_answer_text,
        "submission_valid": bool(answer_line_only and final_answer_text),
        "outcome_state": (
            "correct_valid"
            if correct
            else ("wrong_valid" if prediction is not None else "no_valid_answer")
        ),
    }
