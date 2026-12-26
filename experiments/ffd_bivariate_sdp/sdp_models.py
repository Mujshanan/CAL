"""CVXPY formulations for the exact quadratic-module cone and its dual."""
from __future__ import annotations

from fractions import Fraction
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


def build_reduced_primal_problem(polynomial: Polynomial):
    """Maximize the common eigenvalue lower bound on the exposed 4x4 face."""
    from experiments.ffd_bivariate_sdp.reduced_qm import (
        variable_layout,
    )
    q0 = cp.Variable((4, 4), symmetric=True, name="Q0_reduced")
    q1 = cp.Variable((4, 4), symmetric=True, name="Q1_reduced")
    q2 = cp.Variable((4, 4), symmetric=True, name="Q2_reduced")
    t = cp.Variable(name="relative_margin")
    grams = (q0, q1, q2)
    identity = cp.diag(cp.Constant([1.0, 1.0, 1.0, 1.0]))
    constraints = [q >> t * identity for q in grams]
    # Build each coefficient directly from the exact reduced matching map.
    from experiments.ffd_bivariate_sdp.reduced_qm import matching_matrix
    matrix = matching_matrix()
    exponents = tuple((k, ell) for k in range(5) for ell in range(5))
    layout = variable_layout()
    for row, exponent in enumerate(exponents):
        terms = []
        for col, (tag, i, j) in enumerate(layout):
            coefficient = matrix[row][col]
            if coefficient:
                block = {"q0": q0, "q1": q1, "q2": q2}[tag]
                terms.append(float(coefficient) * block[i, j])
        expression = cp.sum(cp.hstack(terms)) if terms else cp.Constant(0.0)
        constraints.append(expression == float(polynomial.get(exponent, 0)))
    problem = cp.Problem(cp.Maximize(t), constraints)
    return problem, grams, t


def build_reduced_dual_problem(polynomial: Polynomial):
    """Dual separator on the exposed face; moment PSD is imposed on 4x4 blocks."""
    from experiments.ffd_bivariate_sdp.reduced_qm import (
        REDUCED_FULL_INDICES,
    )
    functional = cp.Variable(25, name="L_reduced")
    pairing = sum(
        float(polynomial.get((i, j), 0)) * functional[i * 5 + j]
        for i in range(5) for j in range(5)
    )
    full = (
        _moment_matrix(functional, Q0_BASIS, "one"),
        _moment_matrix(functional, Q1_BASIS, "x(1-x)"),
        _moment_matrix(functional, Q2_BASIS, "y(1-y)"),
    )
    moments = tuple(
        matrix[list(indices), :][:, list(indices)]
        for matrix, indices in zip(full, REDUCED_FULL_INDICES)
    )
    constraints = [pairing == -1] + [matrix >> 0 for matrix in moments]
    problem = cp.Problem(cp.Minimize(cp.sum_squares(functional)), constraints)
    return problem, functional


def build_full_margin_primal_problem(polynomial: Polynomial):
    """Maximize the common eigenvalue margin on the unreduced full PSD cone.

    This is the valid fallback until a sample-specific exposing certificate
    proves a smaller minimal face. It keeps the exact 9/6/6 Gram bases.
    """
    q0 = cp.Variable((9, 9), symmetric=True, name="Q0_full_margin")
    q1 = cp.Variable((6, 6), symmetric=True, name="Q1_full_margin")
    q2 = cp.Variable((6, 6), symmetric=True, name="Q2_full_margin")
    t = cp.Variable(name="full_cone_relative_margin")
    grams = (q0, q1, q2)
    constraints = [q0 >> 0, q1 >> 0, q2 >> 0]
    constraints.extend([
        q0 >> t * cp.diag(cp.Constant([1.0] * 9)),
        q1 >> t * cp.diag(cp.Constant([1.0] * 6)),
        q2 >> t * cp.diag(cp.Constant([1.0] * 6)),
    ])
    constraints.extend(
        _coefficient_expression(q0, q1, q2, exponent)
        == float(polynomial.get(exponent, 0))
        for exponent in MATCHING_EXPONENTS
    )
    return cp.Problem(cp.Maximize(t), constraints), grams, t


def _fraction_inverse(matrix):
    from fractions import Fraction

    n = len(matrix)
    work = [
        [Fraction(value) for value in row]
        + [Fraction(int(i == j)) for j in range(n)]
        for i, row in enumerate(matrix)
    ]
    for col in range(n):
        pivot = next((row for row in range(col, n) if work[row][col]), None)
        if pivot is None:
            raise ValueError("kernel basis Gram matrix is singular")
        work[col], work[pivot] = work[pivot], work[col]
        scale = work[col][col]
        work[col] = [value / scale for value in work[col]]
        for row in range(n):
            if row == col:
                continue
            factor = work[row][col]
            if factor:
                work[row] = [
                    a - factor * b for a, b in zip(work[row], work[col])
                ]
    return [row[n:] for row in work]


def build_exposed_face_primal_problem(polynomial: Polynomial, functional):
    """Build a primal SDP on a face certified by an exact exposing functional.

    The functional must pair to zero with this RHS and have PSD full moment
    matrices. For each Gram block, Z spans the exact rational moment kernel;
    Q=Z R Z^T and Q >= t P, where P is the orthogonal projector onto range(Z).
    Thus t is the smallest eigenvalue on the certified face, not on its
    structurally zero orthogonal complement.
    """
    from experiments.ffd_bivariate_sdp.exact_verifier import (
        verify_exposing_functional,
    )

    exposure = verify_exposing_functional(polynomial, functional)
    if not exposure["verified"]:
        raise ValueError("functional is not an exact exposing certificate")
    bases = (Q0_BASIS, Q1_BASIS, Q2_BASIS)
    grams = []
    projectors = []
    variables = []
    constraints = []
    t = cp.Variable(name="exposed_face_relative_margin")
    for index, (basis, kernel) in enumerate(zip(bases, exposure["kernel_bases"])):
        n, rank = len(basis), len(kernel)
        if rank == 0:
            gram = cp.Constant([[0.0] * n for _ in range(n)])
            projector = cp.Constant([[0.0] * n for _ in range(n)])
        else:
            z_exact = [[kernel[col][row] for col in range(rank)]
                       for row in range(n)]
            gram_exact = [
                [sum((z_exact[k][i] * z_exact[k][j] for k in range(n)),
                     start=Fraction(0))
                 for j in range(rank)]
                for i in range(rank)
            ]
            inverse = _fraction_inverse(gram_exact)
            projector_exact = [
                [
                    sum((z_exact[i][a] * inverse[a][b] * z_exact[j][b]
                         for a in range(rank) for b in range(rank)),
                        start=__import__("fractions").Fraction(0))
                    for j in range(n)
                ]
                for i in range(n)
            ]
            z = cp.Constant([[float(value) for value in row] for row in z_exact])
            reduced = cp.Variable((rank, rank), symmetric=True, name=f"R{index}_face")
            gram = z @ reduced @ z.T
            projector = cp.Constant(
                [[float(value) for value in row] for row in projector_exact]
            )
            constraints.extend([reduced >> 0, gram >> t * projector])
            variables.append(reduced)
        grams.append(gram)
        projectors.append(projector)
    constraints.extend(
        _coefficient_expression(*grams, exponent)
        == float(polynomial.get(exponent, 0))
        for exponent in MATCHING_EXPONENTS
    )
    return cp.Problem(cp.Maximize(t), constraints), tuple(variables), t, exposure
