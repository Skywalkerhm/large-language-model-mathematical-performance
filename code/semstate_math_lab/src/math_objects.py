"""Typed mathematical requests that SymPy does not represent directly."""
from __future__ import annotations

import sympy as sp


class TaylorPolynomial(sp.Function):
    """Unevaluated request P_n[f](x; a), with args (f, x, a, n)."""

    nargs = 4


class VectorDot(sp.Function):
    """Unevaluated real-vector dot-product request with copied components."""

    nargs = 2

    def _latex(self, printer):
        left, right = self.args
        a = ", ".join(printer.doprint(item) for item in left)
        b = ", ".join(printer.doprint(item) for item in right)
        return rf"\langle {a}\rangle \cdot \langle {b}\rangle"


class VectorCross(sp.Function):
    """Unevaluated three-dimensional real-vector cross-product request."""

    nargs = 2

    def _latex(self, printer):
        left, right = self.args
        a = ", ".join(printer.doprint(item) for item in left)
        b = ", ".join(printer.doprint(item) for item in right)
        return rf"\langle {a}\rangle \times \langle {b}\rangle"


class VectorProjectionMagnitude(sp.Function):
    """Unevaluated magnitude of the projection of a onto direction b."""

    nargs = 2

    def _latex(self, printer):
        vector, direction = self.args
        a = ", ".join(printer.doprint(item) for item in vector)
        b = ", ".join(printer.doprint(item) for item in direction)
        return (rf"\left\|\operatorname{{proj}}_{{\langle {b}\rangle}}"
                rf"\langle {a}\rangle\right\|")


class ComplexPolynomialRoots(sp.Function):
    """Unevaluated request for the complete complex roots of p(variable)=0."""

    nargs = 2

    def _latex(self, printer):
        polynomial, variable = self.args
        return (rf"\left\{{{printer.doprint(variable)}\in\mathbb{{C}}:"
                rf"{printer.doprint(polynomial)}=0\right\}}")
