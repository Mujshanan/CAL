"""CVXPY formulations for the exact quadratic-module cone and its dual."""
from __future__ import annotations

from typing import Sequence

import cvxpy as cp

from experiments.ffd_bivariate_sdp.exact_verifier import (
    MATCHING_EXPONENTS,
    Q0_BASIS,
    Q1_BASIS,
    Q2_BASIS,
    Polynomial,
)


def _gram_coefficient(
    matrix: cp.Variable, basis: Sequence[tuple[int, int]], exponent: tuple[int, int]
):
    k, ell = exponent
    terms = [
        matrix[r, s]
        for r, (i, j) in enumerate(basis)
        for s, (a, b) in enumerate(basis)
        if i + a == k and j + b == ell
    ]
    return cp.sum(cp.hstack(terms)) if terms else cp.Constant(0.0)


def _coefficient_expression(
    q0: cp.Variable,
    q1: cp.Variable,
    q2: cp.Variable,
    exponent: tuple[int, int],
):
    k, ell = exponent
    return (
        _gram_coefficient(q0, Q0_BASIS, (k, ell))
        + _gram_coefficient(q1, Q1_BASIS, (k - 1, ell))
        - _gram_coefficient(q1, Q1_BASIS, (k - 2, ell))
        + _gram_coefficient(q2, Q2_BASIS, (k, ell - 1))
        - _gram_coefficient(q2, Q2_BASIS, (k, ell - 2))
    )


def build_primal_problem(polynomial: Polynomial):
    """Build the 87-variable primal feasibility SDP with 25 exact-support rows."""
    q0 = cp.Variable((9, 9), PSD=True, name="Q0")
    q1 = cp.Variable((6, 6), PSD=True, name="Q1")
    q2 = cp.Variable((6, 6), PSD=True, name="Q2")
    constraints = [
        _coefficient_expression(q0, q1, q2, exponent)
        == float(polynomial.get(exponent, 0))
        for exponent in MATCHING_EXPONENTS
    ]
    objective = cp.Minimize(cp.trace(q0) + cp.trace(q1) + cp.trace(q2))
    return cp.Problem(objective, constraints), (q0, q1, q2)


def _moment(functional: cp.Variable, i: int, j: int):
    if not (0 <= i <= 4 and 0 <= j <= 4):
        raise ValueError("moment index outside Q^25")
    return functional[i * 5 + j]


def _moment_matrix(
    functional: cp.Variable,
    basis: Sequence[tuple[int, int]],
    generator: str,
):
    rows = []
    for i, j in basis:
        row = []
        for k, ell in basis:
            a, b = i + k, j + ell
            if generator == "one":
                value = _moment(functional, a, b)
            elif generator == "x(1-x)":
                value = _moment(functional, a + 1, b) - _moment(
                    functional, a + 2, b
                )
            elif generator == "y(1-y)":
                value = _moment(functional, a, b + 1) - _moment(
                    functional, a, b + 2
                )
            else:
                raise ValueError("unknown generator")
            row.append(value)
        rows.append(row)
    return cp.bmat(rows)


def build_dual_problem(polynomial: Polynomial):
    """Build L(a)=-1 with all three quadratic-module moment matrices PSD."""
    functional = cp.Variable(25, name="L")
    pairing = sum(
        float(polynomial.get((i, j), 0)) * functional[i * 5 + j]
        for i in range(5)
        for j in range(5)
    )
    m0 = _moment_matrix(functional, Q0_BASIS, "one")
    m1 = _moment_matrix(functional, Q1_BASIS, "x(1-x)")
    m2 = _moment_matrix(functional, Q2_BASIS, "y(1-y)")
    constraints = [pairing == -1, m0 >> 0, m1 >> 0, m2 >> 0]
    problem = cp.Problem(cp.Minimize(cp.sum_squares(functional)), constraints)
    return problem, functional
