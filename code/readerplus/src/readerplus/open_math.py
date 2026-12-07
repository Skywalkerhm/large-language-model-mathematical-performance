from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

import sympy as sp

from src.expression import ExpressionError, parse_expression


OPEN_SYSTEM_PROMPT = (
    "You are a rigorous mathematical solver. Solve the problem from scratch. "
    "Do not assume that answer choices exist. Show at most 8 concise steps, "
    "check the key constraints, and avoid unsupported claims. End with exactly "
    "one line of the form `Final answer: \\boxed{...}`. Put nothing after it. "
    "If the problem cannot be solved, use `Final answer: \\boxed{UNDETERMINED}`."
)


@dataclass(frozen=True)
class ParsedMathAnswer:
    raw: str
    latex: str
    canonical: str
    value: sp.Basic
    parse_method: str


def extract_last_boxed(text: str) -> str | None:
    marker = r"\boxed{"
    result = None
    offset = 0
    while (start := text.find(marker, offset)) >= 0:
        cursor = start + len(marker)
        body_start = cursor
        depth = 1
        while cursor < len(text) and depth:
            if text[cursor] == "{":
                depth += 1
            elif text[cursor] == "}":
                depth -= 1
            cursor += 1
        if depth == 0:
            result = text[body_start : cursor - 1].strip()
        offset = cursor
    return result


def extract_final_answer(text: str) -> str | None:
    boxed = extract_last_boxed(text or "")
    if boxed:
        return boxed
    matches = list(
        re.finditer(
            r"(?:^|\n)\s*(?:Final answer|最终答案)\s*[:：]\s*(.+?)(?:\n|$)",
            text or "",
            re.I,
        )
    )
    if not matches:
        return None
    raw = matches[-1].group(1).strip()
    raw = re.sub(r"^\\boxed\{(.*)\}$", r"\1", raw).strip()
    return raw or None


def _clean_math(raw: str) -> str:
    value = raw.strip()
    value = re.sub(r"^\\boxed\{(.*)\}$", r"\1", value).strip()
    if value.startswith("$$") and value.endswith("$$"):
        value = value[2:-2].strip()
    elif value.startswith("$") and value.endswith("$"):
        value = value[1:-1].strip()
    value = re.sub(r"^\\\((.*)\\\)$", r"\1", value).strip()
    value = re.sub(r"^\\\[(.*)\\\]$", r"\1", value, flags=re.S).strip()
    value = value.rstrip(".。")
    value = value.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    value = re.sub(r"\\(?:quad|qquad|,|;|!| )", " ", value)
    value = re.sub(r"^\s*[A-Za-z]\s*=\s*", "", value)
    value = re.sub(r"\^\s*\{\\circ\}|\^\\circ|\\degree", "", value)
    value = value.replace(r"\%", "%")
    if value.endswith("%"):
        value = f"({value[:-1]})/100"
    return value.strip()


def _split_top_level_commas(value: str) -> list[str]:
    parts = []
    depth = 0
    start = 0
    for index, char in enumerate(value):
        if char in "({[":
            depth += 1
        elif char in ")}]":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            parts.append(value[start:index].strip())
            start = index + 1
    parts.append(value[start:].strip())
    return parts


def parse_math_answer(text: str) -> ParsedMathAnswer | None:
    raw = extract_final_answer(text)
    if raw is None:
        return None
    cleaned = _clean_math(raw)
    if not cleaned or cleaned.upper() == "UNDETERMINED":
        return None
    tuple_match = re.fullmatch(r"\\left\((.*)\\right\)|\((.*)\)", cleaned, re.S)
    if tuple_match:
        inner = tuple_match.group(1) or tuple_match.group(2)
        parts = _split_top_level_commas(inner)
        if len(parts) > 1:
            try:
                tuple_value = sp.Tuple(
                    *[
                        parse_expression(
                            part,
                            "latex" if "\\" in part else "plain",
                        ).value
                        for part in parts
                    ]
                )
                return ParsedMathAnswer(
                    raw=raw,
                    latex=sp.latex(tuple_value),
                    canonical=sp.srepr(tuple_value),
                    value=tuple_value,
                    parse_method="tuple",
                )
            except (ExpressionError, TypeError, ValueError):
                pass
    attempts = []
    latex_hint = (
        "\\" in cleaned
        or "{" in cleaned
        or "^" in cleaned
        or any(ch in cleaned for ch in "∫∑√")
    )
    syntax = "latex" if latex_hint else "plain"
    attempts.append((syntax, lambda: parse_expression(cleaned, syntax).value))
    if syntax == "latex":
        attempts.append(("plain", lambda: parse_expression(cleaned, "plain").value))
    for method, parser in attempts:
        try:
            value = parser()
            # Avoid pathological sp.simplify calls on large/garbage expressions;
            # compact expressions still get canonicalized.
            try:
                if sp.count_ops(value) <= 60:
                    value = sp.simplify(value)
            except (TypeError, ValueError, NotImplementedError):
                pass
            if isinstance(value, sp.FiniteSet):
                if len(value) != 1:
                    return None
                value = next(iter(value))
            if isinstance(value, tuple):
                value = sp.Tuple(*value)
            if not isinstance(value, sp.Basic):
                return None
            canonical = sp.srepr(value)
            return ParsedMathAnswer(
                raw=raw,
                latex=sp.latex(value),
                canonical=canonical,
                value=value,
                parse_method=method,
            )
        except (ExpressionError, TypeError, ValueError, NotImplementedError):
            continue
    return None


def _is_zero(value: sp.Basic) -> bool:
    # Exact-zero only. Scale-aware approximate comparison lives in
    # _numeric_close / answers_equivalent.
    if value == 0:
        return True
    return False


def _numeric_close(
    left: sp.Basic,
    right: sp.Basic,
    rel_tol: float = 1e-12,
    abs_floor: float = 1e-12,
) -> bool:
    """Scale-aware numeric comparison.

    A fixed absolute tolerance (the old 1e-9) wrongly equated a genuine 1e-10
    answer with 0. Here the tolerance scales with the magnitude of the values:
    d <= rel_tol * max(1, |left|, |right|) + abs_floor.
    """
    try:
        l = complex(sp.N(left, 30))
        r = complex(sp.N(right, 30))
    except (TypeError, ValueError, OverflowError):
        return False
    d = abs(l - r)
    scale = max(1.0, abs(l), abs(r))
    return d <= rel_tol * scale + abs_floor


def answers_equivalent(left: ParsedMathAnswer, right: ParsedMathAnswer) -> bool:
    if left.canonical == right.canonical:
        return True
    if not isinstance(left.value, sp.Expr) or not isinstance(right.value, sp.Expr):
        return left.value == right.value
    if left.value.free_symbols or right.value.free_symbols:
        return False
    if left.value - right.value == 0:
        return True
    return _numeric_close(left.value, right.value)


def select_plurality(
    answers: Iterable[ParsedMathAnswer | None],
) -> tuple[ParsedMathAnswer | None, dict[str, int], bool]:
    clusters: list[ParsedMathAnswer] = []
    counts: list[int] = []
    for answer in answers:
        if answer is None:
            continue
        for index, representative in enumerate(clusters):
            if answers_equivalent(answer, representative):
                counts[index] += 1
                break
        else:
            clusters.append(answer)
            counts.append(1)
    if not clusters:
        return None, {}, False
    top = max(counts)
    winners = [index for index, count in enumerate(counts) if count == top]
    details = {
        cluster.latex: count for cluster, count in zip(clusters, counts)
    }
    if len(winners) != 1:
        return None, details, False
    return clusters[winners[0]], details, True
