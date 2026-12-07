"""Open, typed mathematical expressions backed by SymPy's compositional AST.

No finite word/number list is used here. The parser is intentionally strict:
unparseable input is a coverage failure, never silently approximated.
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

PROJECT = Path(__file__).resolve().parents[1]
VENDOR = PROJECT / "vendor"
if VENDOR.is_dir() and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

import sympy as sp
from sympy.parsing.latex.errors import LaTeXParsingError

from .math_objects import (ComplexPolynomialRoots, TaylorPolynomial, VectorCross,
                           VectorDot, VectorProjectionMagnitude)


class ExpressionError(ValueError):
    """Input or construction cannot be represented by the current grammar."""


@dataclass(frozen=True)
class MathExpression:
    value: sp.Basic | sp.MatrixBase
    origin: str = "constructed"
    source: str | None = None

    @property
    def kind(self) -> str:
        return type(self.value).__name__

    @property
    def canonical(self) -> str:
        return sp.srepr(self.value)

    @property
    def latex(self) -> str:
        return sp.latex(self.value)

    @property
    def free_symbols(self) -> tuple[str, ...]:
        return tuple(sorted(str(s) for s in self.value.free_symbols))

    def as_record(self) -> dict[str, Any]:
        return {"kind": self.kind, "latex": self.latex, "canonical": self.canonical,
                "free_symbols": self.free_symbols, "origin": self.origin, "source": self.source}


def _numeric(literal: str) -> sp.Basic:
    try:
        if literal.lower().endswith("j"):
            return sp.I * sp.Rational(literal[:-1])
        return sp.Rational(literal)
    except Exception as exc:
        raise ExpressionError(f"invalid numeric literal: {literal}") from exc


_CONSTANTS: dict[str, sp.Basic] = {"pi": sp.pi, "π": sp.pi, "E": sp.E, "I": sp.I,
                                    "oo": sp.oo, "infinity": sp.oo, "true": sp.true,
                                    "false": sp.false}
_FUNCTIONS = {"sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
              "cot": sp.cot, "sec": sp.sec, "csc": sp.csc,
              "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh, "coth": sp.coth,
              "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
              "arcsin": sp.asin, "arccos": sp.acos, "arctan": sp.atan,
              "exp": sp.exp, "log": sp.log,
              "sqrt": sp.sqrt, "abs": sp.Abs, "gamma": sp.gamma,
              "factorial": sp.factorial, "floor": sp.floor, "ceiling": sp.ceiling,
              "Derivative": sp.Derivative, "Integral": sp.Integral,
              "TaylorPolynomial": TaylorPolynomial, "VectorDot": VectorDot,
              "VectorCross": VectorCross,
              "VectorProjectionMagnitude": VectorProjectionMagnitude,
              "ComplexPolynomialRoots": ComplexPolynomialRoots,
              "Limit": sp.Limit, "Sum": sp.Sum, "Product": sp.Product,
              "Eq": sp.Eq, "Ne": sp.Ne, "Lt": sp.Lt, "Le": sp.Le,
              "Gt": sp.Gt, "Ge": sp.Ge, "And": sp.And, "Or": sp.Or,
              "Not": sp.Not, "Piecewise": sp.Piecewise, "Matrix": sp.Matrix,
              "ImmutableMatrix": sp.ImmutableMatrix}

# SymPy's LaTeX parser silently interprets an unknown `\foo{x}` as foo*x.
# Reject that corruption. Arbitrary custom functions remain available through
# plain syntax (`foo(x)`); unsupported LaTeX operator names fail explicitly.
_LATEX_COMMANDS = set("""
frac dfrac tfrac cfrac sqrt root left right big Big bigg Bigg
sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth
exp log ln lim limsup liminf sup inf max min arg det tr dim ker
int iint iiint oint oiint oiiint sum prod partial nabla infty
cdot times div pm mp le leq ge geq neq ne approx sim simeq cong equiv
to rightarrow leftarrow mapsto implies iff land lor neg forall exists
in notin subset subseteq supset supseteq cup cap emptyset setminus
mathbb mathcal mathfrak mathrm mathit mathbf operatorname text
vec hat bar overline underline dot ddot tilde widehat widetilde
begin end bmatrix pmatrix matrix vmatrix Vmatrix cases aligned align
alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota
kappa lambda mu nu xi omicron pi varpi rho varrho sigma varsigma tau
upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma
Upsilon Phi Psi Omega ell Re Im prime cdots ldots vdots ddots
quad qquad boxed underbrace overbrace mathop limits nolimits
""".split())


_UNBRACED_NUMERIC_SCRIPT = re.compile(r"([\^_])([+-]?(?:\d+(?:\.\d+)?|\.\d+))(?![\d.])")
_KNOWN_OPERATOR_NAMES = {"asin": "arcsin", "acos": "arccos", "atan": "arctan"}
_OPERATOR_NAME = re.compile(r"\\operatorname\{([A-Za-z][A-Za-z0-9]*)\}")
_VECTOR_COMMAND = re.compile(r"\\(?:mathbf|vec)(?![A-Za-z])")


def _brace_numeric_scripts(source: str) -> str:
    """Preserve a script's numeric boundary before the LaTeX parser drops spaces.

    SymPy's parser reads ``\\int_0^1 6x`` as an upper bound of 16 and
    ``\\sin^2 3x`` as power 23. Braces express the ordinary LaTeX meaning
    without changing scripts that are already braced.
    """
    return _UNBRACED_NUMERIC_SCRIPT.sub(lambda match: f"{match.group(1)}{{{match.group(2)}}}", source)


def _normalize_supported_latex(source: str) -> str:
    r"""Handle known inverse functions and fail closed on vector notation.

    The SymPy ANTLR parser treats ``\operatorname{asin}`` and ``\mathbf{r}``
    as products of letters. Such an AST is worse than an explicit coverage
    error because it can pass later symbolic checks for the wrong problem.
    """
    if _VECTOR_COMMAND.search(source):
        raise ExpressionError("vector notation needs a vector-valued parser; scalar interpretation refused")

    def replace_operator(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in _KNOWN_OPERATOR_NAMES:
            raise ExpressionError(f"unsupported LaTeX operator name: {name}")
        return "\\" + _KNOWN_OPERATOR_NAMES[name]

    return _OPERATOR_NAME.sub(replace_operator, source)


def _safe_ast(node: ast.AST, source: str) -> Any:
    if isinstance(node, ast.Name):
        if node.id.startswith("__"):
            raise ExpressionError("reserved symbol name")
        return _CONSTANTS.get(node.id, sp.Symbol(node.id))
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return sp.true if node.value else sp.false
        if isinstance(node.value, (int, float, complex)):
            literal = ast.get_source_segment(source, node)
            if literal is None:
                raise ExpressionError("numeric source unavailable")
            return _numeric(literal)
        raise ExpressionError("only numeric constants are allowed")
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(_safe_ast(x, source) for x in node.elts)
    if isinstance(node, ast.UnaryOp):
        value = _safe_ast(node.operand, source)
        if isinstance(node.op, ast.USub): return -value
        if isinstance(node.op, ast.UAdd): return value
        if isinstance(node.op, ast.Not): return sp.Not(value)
    if isinstance(node, ast.BinOp):
        left, right = _safe_ast(node.left, source), _safe_ast(node.right, source)
        if isinstance(node.op, ast.Add): return left + right
        if isinstance(node.op, ast.Sub): return left - right
        if isinstance(node.op, ast.Mult): return left * right
        if isinstance(node.op, ast.Div): return left / right
        if isinstance(node.op, ast.Pow): return left ** right
        if isinstance(node.op, ast.Mod): return sp.Mod(left, right)
    if isinstance(node, ast.BoolOp):
        args = [_safe_ast(x, source) for x in node.values]
        if isinstance(node.op, ast.And): return sp.And(*args)
        if isinstance(node.op, ast.Or): return sp.Or(*args)
    if isinstance(node, ast.Compare):
        operators = {ast.Eq: sp.Eq, ast.NotEq: sp.Ne, ast.Lt: sp.Lt,
                     ast.LtE: sp.Le, ast.Gt: sp.Gt, ast.GtE: sp.Ge}
        left = _safe_ast(node.left, source)
        clauses = []
        for op, comparator in zip(node.ops, node.comparators):
            relation = next((fn for cls, fn in operators.items() if isinstance(op, cls)), None)
            if relation is None:
                raise ExpressionError("unsupported comparison")
            right = _safe_ast(comparator, source)
            clauses.append(relation(left, right, evaluate=False))
            left = right
        return sp.And(*clauses) if len(clauses) > 1 else clauses[0]
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.keywords:
            raise ExpressionError("only direct function calls without keyword arguments are allowed")
        name = node.func.id
        if name.startswith("__"):
            raise ExpressionError("reserved function name")
        args = [_safe_ast(x, source) for x in node.args]
        function = _FUNCTIONS.get(name)
        try:
            if function is not None:
                return function(*args)
            return sp.Function(name)(*args)
        except Exception as exc:
            raise ExpressionError(f"invalid arguments for {name}: {exc}") from exc
    raise ExpressionError(f"unsupported syntax: {type(node).__name__}")


def parse_expression(source: str, syntax: str = "auto") -> MathExpression:
    source = source.strip()
    if not source:
        raise ExpressionError("empty expression")
    if syntax not in {"auto", "latex", "plain"}:
        raise ExpressionError(f"unknown syntax: {syntax}")
    if source.startswith("$$") and source.endswith("$$"):
        source = source[2:-2].strip()
    elif source.startswith("$") and source.endswith("$"):
        source = source[1:-1].strip()
    if syntax == "auto":
        syntax = "latex" if "\\" in source or any(c in source for c in "∫∑√") else "plain"
    try:
        if syntax == "latex":
            source = _normalize_supported_latex(source)
            unknown = sorted(set(re.findall(r"\\([A-Za-z]+)", source)) - _LATEX_COMMANDS)
            if unknown:
                raise ExpressionError(f"unsupported LaTeX command(s): {', '.join(unknown)}")
            from sympy.parsing.latex import parse_latex
            source = _brace_numeric_scripts(source)
            try:
                value = parse_latex(source, strict=True)
            except LaTeXParsingError:
                # SymPy's ANTLR parser rejects some ordinary paired size
                # delimiters (for example \left(x+1\right)^2). These commands
                # change only delimiter size, so a strict second parse is safe.
                if "\\left" not in source and "\\right" not in source:
                    raise
                value = parse_latex(source.replace("\\left", "").replace("\\right", ""),
                                    strict=True)
            # SymPy's LaTeX parser may return a free Symbol('pi') for \pi.
            # The explicit LaTeX command denotes the constant, not a variable
            # over which candidate generation should differentiate/integrate.
            if re.search(r"\\pi(?![A-Za-z])", source):
                value = value.xreplace({sp.Symbol("pi"): sp.pi})
            # Ordinary calculus notation e^x denotes the exponential base.
            # Keep a standalone symbol e untouched for user-defined variables.
            if re.search(r"e\s*\^", source):
                value = value.xreplace({sp.Symbol("e"): sp.E})
        else:
            tree = ast.parse(source, mode="eval")
            value = _safe_ast(tree.body, source)
    except (SyntaxError, ImportError, TypeError, ValueError,
            NotImplementedError, LaTeXParsingError) as exc:
        raise ExpressionError(f"{syntax} parse failed: {exc}") from exc
    if not isinstance(value, (sp.Basic, sp.MatrixBase)):
        raise ExpressionError("parser produced a non-mathematical object")
    return MathExpression(value=value, origin=f"parsed:{syntax}", source=source)


def compose(operation: str, *arguments: MathExpression | sp.Basic | str) -> MathExpression:
    """Construct expressions recursively; arguments may carry arbitrary names/numbers."""
    def unwrap(item: Any) -> Any:
        if isinstance(item, MathExpression): return item.value
        if isinstance(item, (tuple, list)): return tuple(unwrap(x) for x in item)
        return item
    values = [unwrap(a) for a in arguments]
    try:
        if operation == "symbol":
            if len(values) != 1 or not isinstance(values[0], str) or not values[0]:
                raise ExpressionError("symbol requires a non-empty name")
            value = sp.Symbol(values[0])
        elif operation == "number":
            if len(values) != 1:
                raise ExpressionError("number requires one literal")
            value = _numeric(str(values[0]))
        elif operation == "add": value = sp.Add(*values, evaluate=False)
        elif operation == "subtract": value = sp.Add(values[0], -values[1], evaluate=False)
        elif operation == "multiply": value = sp.Mul(*values, evaluate=False)
        elif operation == "divide": value = sp.Mul(values[0], sp.Pow(values[1], -1, evaluate=False), evaluate=False)
        elif operation == "power": value = sp.Pow(*values, evaluate=False)
        elif operation == "differentiate": value = sp.Derivative(*values)
        elif operation == "integrate": value = sp.Integral(*values)
        elif operation == "limit": value = sp.Limit(*values)
        elif operation == "sum": value = sp.Sum(*values)
        elif operation == "product": value = sp.Product(*values)
        elif operation == "matrix": value = sp.ImmutableMatrix(values[0])
        elif operation == "piecewise": value = sp.Piecewise(*values)
        elif operation == "equation": value = sp.Eq(*values, evaluate=False)
        elif operation == "less_than": value = sp.Lt(*values, evaluate=False)
        elif operation == "less_equal": value = sp.Le(*values, evaluate=False)
        elif operation == "greater_than": value = sp.Gt(*values, evaluate=False)
        elif operation == "greater_equal": value = sp.Ge(*values, evaluate=False)
        elif operation == "logical_and": value = sp.And(*values)
        elif operation == "logical_or": value = sp.Or(*values)
        elif operation == "equation_system": value = sp.And(*values)
        elif operation == "function":
            if len(values) < 1 or not isinstance(values[0], str):
                raise ExpressionError("function requires an open function name")
            value = sp.Function(values[0])(*values[1:])
        elif operation == "custom_operation":
            if len(values) < 1 or not isinstance(values[0], str):
                raise ExpressionError("custom operation requires a name")
            value = sp.Function(values[0])(*values[1:])
        elif operation == "substitute":
            if len(values) != 3:
                raise ExpressionError("substitute requires expression, variable, replacement")
            value = values[0].subs(values[1], values[2], simultaneous=True)
        else:
            raise ExpressionError(f"unsupported constructor: {operation}")
    except (TypeError, ValueError) as exc:
        raise ExpressionError(f"construction failed for {operation}: {exc}") from exc
    if not isinstance(value, (sp.Basic, sp.MatrixBase)):
        raise ExpressionError("constructor produced a non-mathematical object")
    return MathExpression(value, origin=f"constructed:{operation}")


def subexpressions(expression: MathExpression) -> Iterable[MathExpression]:
    seen: set[str] = set()
    for node in sp.preorder_traversal(expression.value):
        if not isinstance(node, (sp.Basic, sp.MatrixBase)):
            continue
        key = sp.srepr(node)
        if key not in seen:
            seen.add(key)
            yield MathExpression(node, origin="copy", source=expression.source)


_MATH_SPANS = re.compile(r"\$\$(.*?)\$\$|(?<!\$)\$(?!\$)(.*?)(?<!\$)\$(?!\$)|\\\((.*?)\\\)|\\\[(.*?)\\\]", re.DOTALL)


def extract_math_spans(text: str) -> tuple[list[MathExpression], list[dict[str, str]]]:
    parsed: list[MathExpression] = []
    failures: list[dict[str, str]] = []
    for match in _MATH_SPANS.finditer(text):
        raw = next(group for group in match.groups() if group is not None)
        try:
            parsed.append(parse_expression(raw, "latex"))
        except ExpressionError as exc:
            failures.append({"source": raw, "error": str(exc)})
    return parsed, failures
