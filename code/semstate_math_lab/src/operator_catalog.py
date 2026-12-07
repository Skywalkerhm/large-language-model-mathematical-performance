"""Compact, question-conditioned hints for the typed target proposal stage.

Hints advertise representable target forms, not solutions. The parser and
verifier remain authoritative; a missing hint never forbids a valid target.
"""
from __future__ import annotations

import re


TASK_NAMES = (
    "differentiate", "integrate", "limit", "summation", "solve_equation",
    "taylor_polynomial", "vector_dot", "vector_cross",
    "vector_projection_magnitude", "complex_polynomial_roots",
)

_HINTS = (
    (r"\b(?:derivativ\w*|differentiat\w*)\b|求导|导数|偏导",
     "differentiate: Derivative(x**2,x)"),
    (r"\b(?:integral|integrat\w*|antiderivative)\b|积分",
     "integrate: Integral(x**2,x)"),
    (r"\b(?:limit|lim_)\b|极限",
     "limit: Limit(sin(x)/x,x,0)"),
    (r"\b(?:sum|series|summation)\b|级数|求和",
     "summation: Sum(1/n**2,(n,1,oo))"),
    (r"\b(?:solve|equation|roots?)\b|方程|求根",
     "solve_equation: Eq(x**2-1,0); only one real variable"),
    (r"\bTaylor\b|泰勒",
     "taylor_polynomial: TaylorPolynomial(exp(x),x,0,3)"),
    (r"\b(?:dot|inner)\s+product\b|[·⋅]|内积|点积",
     "vector_dot: VectorDot((1,2),(3,4)); explicit dot request"),
    (r"\b(?:cross|vector)\s+product\b|[×]|\\times\b|\b[A-Za-z]\s+[xX]\s+[A-Za-z]\b|叉积|叉乘",
     "vector_cross: VectorCross((1,2,3),(4,5,6)); exactly two 3D vectors"),
    (r"\b(?:projection|projected)\b|\bmagnitude\s+of\s+(?:the\s+)?(?:component|portion)\b|投影",
     "vector_projection_magnitude: VectorProjectionMagnitude((0,0,-10),(1,-2,-5))"),
    (r"\b(?:complex|polar)\b.{0,60}\broots?\b|复数根|极坐标根",
     "complex_polynomial_roots: ComplexPolynomialRoots(x**4+1,x)"),
)


def target_catalog_prompt(question: str) -> str:
    """Return a short relevant catalog without assuming the problem is solved."""
    relevant = [hint for pattern, hint in _HINTS if re.search(pattern, question, re.I)]
    names = ", ".join(TASK_NAMES)
    examples = "; ".join(relevant[:3]) if relevant else "No specific form recognized."
    return f"Supported task names: {names}. Relevant target forms: {examples}"


def step_catalog_prompt(actions: tuple[str, ...]) -> str:
    """Expose only currently offered step names to a Qwen step proposal.

    The list is advisory: an offered operation can still fail execution or
    verification, and Qwen must provide a new expression rather than claim
    that an action succeeded.
    """
    names = ", ".join(dict.fromkeys(actions)) if actions else "none"
    return (f"Current structural step operators: {names}. "
            "These names are planning hints, not completed computations. ")
