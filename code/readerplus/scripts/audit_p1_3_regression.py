from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sympy as sp  # noqa: E402

from readerplus.open_math import _numeric_close, answers_equivalent, parse_math_answer  # noqa: E402


def eq(a: str, b: str) -> bool:
    left = parse_math_answer(f"Final answer: \\boxed{{{a}}}")
    right = parse_math_answer(f"Final answer: \\boxed{{{b}}}")
    if left is None or right is None:
        return False
    return answers_equivalent(left, right)


def extract_direct_label(text: str) -> int | None:
    t = (text or "").strip()
    m = re.fullmatch(r"(?:Final answer:\s*)?([1-4])[.)\s]*", t, re.I)
    return int(m.group(1)) - 1 if m else None


def extract_reason_label(text: str) -> int | None:
    matches = re.findall(r"Final answer:\s*([1-4])", text or "", re.I)
    if not matches:
        return None
    if len(set(matches)) != 1:
        return None
    return int(matches[-1]) - 1


CASES = [
    ("fraction vs decimal", eq(r"\frac{1}{2}", "0.5"), True),
    ("percent vs decimal", eq(r"50\%", "0.5"), True),
    ("exact fraction vs decimal", eq(r"\frac{243}{8}", "30.375"), True),
    ("different integers", eq("2", "5"), False),
    ("tiny non-zero not zero", _numeric_close(sp.Rational(1, 10**10), sp.Integer(0)), False),
    ("float noise equal", _numeric_close(sp.Float(0.1) + sp.Float(0.2), sp.Float(0.3)), True),
    ("large integer real diff", _numeric_close(sp.Integer(10**10), sp.Integer(10**10) + 1), False),
    ("B-direct bare label", extract_direct_label("4"), 3),
    ("B-direct prose label", extract_direct_label("The answer is 4"), None),
    ("B-direct arithmetic text", extract_direct_label("2+2=4"), None),
    ("B-reason single", extract_reason_label("reasoning...\nFinal answer: 3"), 2),
    ("B-reason repeated same", extract_reason_label("Final answer: 3\nFinal answer: 3"), 2),
    ("B-reason conflicting", extract_reason_label("Final answer: 3\nFinal answer: 4"), None),
]


def main() -> None:
    failed = 0
    lines = ["# 评分回归样例（P1-3）", "", "| 用例 | 期望 | 实际 | 结果 |", "|---|---|---|---|"]
    for name, got, want in CASES:
        ok = got == want
        failed += 0 if ok else 1
        lines.append(f"| {name} | {want} | {got} | {'PASS' if ok else 'FAIL'} |")
    lines.append("")
    lines.append(f"通过 {len(CASES)-failed}/{len(CASES)}，失败 {failed}。")
    out = ROOT / "reports" / "audit" / "SCORER_REGRESSION_CASES.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
