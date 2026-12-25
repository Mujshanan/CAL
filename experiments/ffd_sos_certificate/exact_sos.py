"""Exact rational discharge for numerical SOS Gram matrices.

The routine rationalizes the floating-point Gram matrices, adds a small
rational diagonal shift, and proves positive definiteness by exact Fraction
LDL^T pivots. The shift and coefficient-identity residual are paid for by a
uniform polynomial bound on [-1,1]^2. The returned lower bound is therefore
valid for the polynomial whose coefficients are the supplied IEEE floats
interpreted exactly as binary rationals.
"""
from __future__ import annotations

from fractions import Fraction
import math

import numpy as np


def _q(value: float, denominator: int = 10**9) -> Fraction:
    if not math.isfinite(float(value)):
        raise ValueError("non-finite coefficient in exact SOS discharge")
    return Fraction(float(value)).limit_denominator(denominator)


def _ldlt_positive_definite(matrix: list[list[Fraction]]) -> bool:
    """Exact unpivoted LDL^T test; success proves rational positive definiteness."""
    n = len(matrix)
    L = [[Fraction(0) for _ in range(n)] for _ in range(n)]
    D = [Fraction(0) for _ in range(n)]
    for k in range(n):
        pivot = matrix[k][k] - sum(
            (L[k][j] * L[k][j] * D[j] for j in range(k)), Fraction(0)
        )
        if pivot <= 0:
            return False
        D[k] = pivot
        L[k][k] = Fraction(1)
        for i in range(k + 1, n):
            numerator = matrix[i][k] - sum(
                (L[i][j] * L[k][j] * D[j] for j in range(k)), Fraction(0)
            )
            L[i][k] = numerator / pivot
    return True


def _basis(degree: int):
    return [(i, j) for i in range(degree + 1) for j in range(degree + 1 - i)]


def _multipliers(d: int):
    return [
        ({(0, 0): 1}, d),
        ({(0, 0): 1, (2, 0): -1}, d - 1),
        ({(0, 0): 1, (0, 2): -1}, d - 1),
        ({(0, 0): 1, (2, 0): -1, (0, 2): -1, (2, 2): 1}, d - 2),
    ]


def certify_sos_lower_bound(
    g, t: float, grams, denominator: int = 10**9,
    coefficient_error_l1: float | Fraction = 0,
):
    """Return an exact-rational lower bound on the box [-1,1]^2.

    If Ghat denotes the rationalized numerical Gram matrices and delta I is
    added to each, the exact coefficient residual r is paid for by
        epsilon = ||r||_1 + delta * sum_i dim(G_i).
    On the box every localizer lies in [0,1] and every monomial has magnitude
    at most one, so the added diagonal polynomial is bounded above by the
    second term. coefficient_error_l1 is an externally established bound on
    the l1 sum of coefficient radii between the intended polynomial and g;
    it is subtracted separately. Without it, only the supplied polynomial is
    certified.
    """
    if not g:
        raise ValueError("empty polynomial")
    coefficient_error = (
        coefficient_error_l1
        if isinstance(coefficient_error_l1, Fraction)
        else Fraction(str(coefficient_error_l1))
    )
    if coefficient_error < 0:
        raise ValueError("coefficient_error_l1 must be nonnegative")
    degree = max(a + b for a, b in g)
    d = math.ceil(degree / 2)
    if d < 2 or len(grams) != 4:
        raise ValueError("expected the four-localizer SOS representation")

    target = {key: Fraction.from_float(float(value)) for key, value in g.items()}
    tq = Fraction.from_float(float(t))
    specs = _multipliers(d)
    rational_grams = []
    bases = []
    min_eigs = []
    for G, (_, basis_degree) in zip(grams, specs):
        A = np.asarray(G, dtype=float)
        if A.ndim != 2 or A.shape[0] != A.shape[1]:
            raise ValueError("Gram matrix must be square")
        if A.shape[0] != len(_basis(basis_degree)):
            raise ValueError("Gram dimension does not match SOS monomial basis")
        min_eigs.append(float(np.linalg.eigvalsh((A + A.T) / 2).min()))
        Q = [[_q(0.5 * (A[i, j] + A[j, i]), denominator)
              for j in range(A.shape[1])] for i in range(A.shape[0])]
        rational_grams.append(Q)
        bases.append(_basis(basis_degree))

    # Select a rational diagonal shift and retry until exact LDL proves PD.
    worst = min(min_eigs)
    shift_float = max(1e-12, -worst + 1e-8)
    shift = Fraction(str(shift_float)).limit_denominator(10**12)
    for _ in range(8):
        shifted = []
        all_ok = True
        for Q in rational_grams:
            M = [row[:] for row in Q]
            for i in range(len(M)):
                M[i][i] += shift
            if not _ldlt_positive_definite(M):
                all_ok = False
                break
            shifted.append(M)
        if all_ok:
            break
        shift *= 10
    else:
        raise ArithmeticError("could not prove shifted rational Gram matrices PD")

    rhs = {}
    for M, basis, (multiplier, _) in zip(rational_grams, bases, specs):
        for i, (a, b) in enumerate(basis):
            for j, (c, e) in enumerate(basis):
                for (mx, my), factor in multiplier.items():
                    key = (a + c + mx, b + e + my)
                    rhs[key] = rhs.get(key, Fraction(0)) + factor * M[i][j]

    residual = dict(target)
    residual[(0, 0)] = residual.get((0, 0), Fraction(0)) - tq
    for key, value in rhs.items():
        residual[key] = residual.get(key, Fraction(0)) - value
    residual_l1 = sum((abs(value) for value in residual.values()), Fraction(0))
    shift_allowance = shift * sum(len(basis) for basis in bases)
    epsilon = residual_l1 + shift_allowance + coefficient_error
    certified_lower = tq - epsilon
    certified_lower_float = float(certified_lower)
    if Fraction.from_float(certified_lower_float) > certified_lower:
        certified_lower_float = math.nextafter(certified_lower_float, -math.inf)
    return {
        "certified_lower": certified_lower,
        "certified_lower_float": certified_lower_float,
        "diagonal_shift": shift,
        "identity_residual_l1": residual_l1,
        "shift_allowance": shift_allowance,
        "coefficient_error_l1": coefficient_error,
        "epsilon": epsilon,
        "original_min_eigenvalues": min_eigs,
        "gram_dimensions": [len(basis) for basis in bases],
        "exact_ldlt_positive_definite": True,
        "rational_denominator_limit": denominator,
    }
