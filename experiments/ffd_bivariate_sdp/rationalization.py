"""Rationalization and exact affine repair for numerical SDP candidates."""
from __future__ import annotations

from fractions import Fraction
from typing import Sequence

from experiments.ffd_bivariate_sdp.exact_verifier import (
    MATCHING_EXPONENTS,
    Q0_BASIS,
    Q1_BASIS,
    Q2_BASIS,
    Polynomial,
    exact_psd_ldlt,
    poly_mul,
    verify_dual_certificate,
    verify_primal_certificate,
)

Q = Fraction


def _variable_layout():
    layout = []
    for tag, basis in (("q0", Q0_BASIS), ("q1", Q1_BASIS), ("q2", Q2_BASIS)):
        for row in range(len(basis)):
            for col in range(row, len(basis)):
                layout.append((tag, row, col))
    # Preserve rounded diagonal entries (the PSD-critical coordinates) as
    # nullspace variables whenever possible.  The constant Q0 diagonal is
    # still necessarily a pivot for the constant polynomial coefficient.
    return sorted(layout, key=lambda item: item[1] == item[2])


def _unit_gram_polynomial(tag: str, row: int, col: int) -> Polynomial:
    basis = {"q0": Q0_BASIS, "q1": Q1_BASIS, "q2": Q2_BASIS}[tag]
    i, j = basis[row]
    k, ell = basis[col]
    scale = Q(1) if row == col else Q(2)
    gram = {(i + k, j + ell): scale}
    if tag == "q0":
        return gram
    if tag == "q1":
        return poly_mul(gram, {(1, 0): Q(1), (2, 0): Q(-1)})
    return poly_mul(gram, {(0, 1): Q(1), (0, 2): Q(-1)})


def matching_matrix() -> tuple[tuple[Fraction, ...], ...]:
    """Exact 25x87 map from independent upper-triangle Gram entries."""
    columns = [
        _unit_gram_polynomial(*descriptor)
        for descriptor in _variable_layout()
    ]
    return tuple(
        tuple(column.get(exponent, Q(0)) for column in columns)
        for exponent in MATCHING_EXPONENTS
    )


def _independent_columns(
    matrix: Sequence[Sequence[Fraction]],
) -> tuple[int, ...]:
    work = [[Q(value) for value in row] for row in matrix]
    row_count = len(work)
    column_count = len(work[0])
    pivot_columns = []
    pivot_row = 0
    for column in range(column_count):
        selected = next(
            (r for r in range(pivot_row, row_count) if work[r][column] != 0),
            None,
        )
        if selected is None:
            continue
        work[pivot_row], work[selected] = work[selected], work[pivot_row]
        pivot = work[pivot_row][column]
        for c in range(column, column_count):
            work[pivot_row][c] /= pivot
        for r in range(pivot_row + 1, row_count):
            factor = work[r][column]
            if factor:
                for c in range(column, column_count):
                    work[r][c] -= factor * work[pivot_row][c]
        pivot_columns.append(column)
        pivot_row += 1
        if pivot_row == row_count:
            break
    return tuple(pivot_columns)


def _solve_square(
    matrix: Sequence[Sequence[Fraction]], rhs: Sequence[Fraction]
) -> tuple[Fraction, ...]:
    n = len(matrix)
    if n == 0 or len(rhs) != n or any(len(row) != n for row in matrix):
        raise ValueError("expected a nonempty square linear system")
    work = [
        [Q(value) for value in matrix[row]] + [Q(rhs[row])]
        for row in range(n)
    ]
    for column in range(n):
        selected = next(
            (r for r in range(column, n) if work[r][column] != 0),
            None,
        )
        if selected is None:
            raise ValueError("singular exact correction system")
        work[column], work[selected] = work[selected], work[column]
        pivot = work[column][column]
        work[column] = [value / pivot for value in work[column]]
        for row in range(n):
            if row == column:
                continue
            factor = work[row][column]
            if factor:
                work[row] = [
                    work[row][c] - factor * work[column][c]
                    for c in range(n + 1)
                ]
    return tuple(work[row][-1] for row in range(n))


def _fractionalize(value: float, denominator_bound: int) -> Fraction:
    if denominator_bound <= 0:
        raise ValueError("denominator_bound must be positive")
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("solver candidate contains a non-finite value")
    return Q(float(value)).limit_denominator(denominator_bound)


def _candidate_vector(
    matrices: Sequence[Sequence[Sequence[float]]],
    denominator_bound: int,
) -> tuple[Fraction, ...]:
    expected = (9, 6, 6)
    if len(matrices) != 3:
        raise ValueError("three Gram matrices are required")
    values = []
    matrix_by_tag = dict(zip(("q0", "q1", "q2"), matrices))
    for tag, row, col in _variable_layout():
        matrix = matrix_by_tag[tag]
        size = {"q0": expected[0], "q1": expected[1], "q2": expected[2]}[tag]
        if matrix is None or len(matrix) != size or any(len(item) != size for item in matrix):
            raise ValueError("solver Gram matrix has an invalid shape")
        symmetric_value = (float(matrix[row][col]) + float(matrix[col][row])) / 2
        values.append(_fractionalize(symmetric_value, denominator_bound))
    return tuple(values)


def _rebuild_grams(
    vector: Sequence[Fraction],
) -> tuple[list[list[Fraction]], list[list[Fraction]], list[list[Fraction]]]:
    matrices = {
        "q0": [[Q(0) for _ in range(9)] for _ in range(9)],
        "q1": [[Q(0) for _ in range(6)] for _ in range(6)],
        "q2": [[Q(0) for _ in range(6)] for _ in range(6)],
    }
    for value, (tag, row, col) in zip(vector, _variable_layout()):
        matrices[tag][row][col] = Q(value)
        matrices[tag][col][row] = Q(value)
    return matrices["q0"], matrices["q1"], matrices["q2"]


def rationalize_primal_candidate(
    polynomial: Polynomial,
    matrices: Sequence[Sequence[Sequence[float]]],
    *,
    denominator_bound: int = 1_000_000,
) -> dict[str, object]:
    """Round, preserve free variables, and solve pivot variables exactly.

    The exact matching map is A in Q^(25x87).  Its pivot columns are fixed by
    deterministic rational elimination.  The rounded non-pivot coordinates
    (the nullspace coordinates) are held fixed; the 25 pivot coordinates are
    solved exactly so A*x=a.  The repaired Gram matrices must then pass exact
    rational PSD checks.
    """
    layout = _variable_layout()
    a_matrix = matching_matrix()
    pivots = _independent_columns(a_matrix)
    if len(pivots) != 25:
        return {
            "verified": False,
            "reason": "matching_map_rank_not_25",
            "rank": len(pivots),
            "denominator_bound": denominator_bound,
        }

    rounded = list(_candidate_vector(matrices, denominator_bound))
    free = tuple(index for index in range(len(layout)) if index not in pivots)
    pivot_matrix = [
        [a_matrix[row][column] for column in pivots]
        for row in range(25)
    ]
    diagonal_free = tuple(
        index for index in free if layout[index][1] == layout[index][2]
    )
    regularization_levels = tuple(
        Q(0) if exponent == 0 else Q(1, 10**exponent)
        for exponent in (0, 14, 12, 10, 8, 6)
    )
    attempts = []
    selected = None

    for regularization in regularization_levels:
        free_values = rounded[:]
        for index in diagonal_free:
            free_values[index] += regularization

        rhs = []
        for row, exponent in enumerate(MATCHING_EXPONENTS):
            residual = Q(polynomial.get(exponent, 0))
            residual -= sum(
                (
                    a_matrix[row][column] * free_values[column]
                    for column in free
                ),
                Q(0),
            )
            rhs.append(residual)
        pivot_values = _solve_square(pivot_matrix, rhs)
        corrected = free_values[:]
        for column, value in zip(pivots, pivot_values):
            corrected[column] = value

        q0, q1, q2 = _rebuild_grams(corrected)
        exact = verify_primal_certificate(polynomial, q0, q1, q2)
        psd = [
            exact_psd_ldlt(q0),
            exact_psd_ldlt(q1),
            exact_psd_ldlt(q2),
        ]
        max_correction = max(
            (abs(corrected[index] - rounded[index]) for index in pivots),
            default=Q(0),
        )
        failure_pivots = {
            f"Q{index}": item.get("failure_pivot")
            for index, item in enumerate(psd)
            if not item["is_psd"]
        }
        attempts.append({
            "diagonal_regularization": regularization,
            "verified": exact["verified"],
            "psd_failure_pivots": failure_pivots,
        })
        selected = {
            "verified": exact["verified"],
            "reason": (
                "verified" if exact["verified"] else "exact_psd_or_identity_failed"
            ),
            "denominator_bound": denominator_bound,
            "matching_rank": len(pivots),
            "pivot_columns": pivots,
            "max_pivot_correction": max_correction,
            "diagonal_regularization": regularization,
            "regularization_attempts": tuple(attempts),
            "gram_matrices": (q0, q1, q2),
            "exact_verification": exact,
            "psd_margins": {
                f"Q{index}": (
                    item["failure_pivot"]
                    if not item["is_psd"]
                    else min(item["pivots"], default=Q(0))
                )
                for index, item in enumerate(psd)
            },
            "psd_failure_pivots": failure_pivots,
            "psd_failure_indices": {
                f"Q{index}": item.get("failure_index")
                for index, item in enumerate(psd)
                if not item["is_psd"]
            },
        }
        if exact["verified"]:
            break

    return selected


def rationalize_dual_candidate(
    polynomial: Polynomial,
    values: Sequence[float],
    *,
    denominator_bound: int = 1_000_000,
) -> dict[str, object]:
    """Rationalize L, scale it to L(a)=-1, then verify all PSD matrices."""
    if len(values) != 25:
        raise ValueError("dual candidate must contain 25 values")
    functional = tuple(
        _fractionalize(float(value), denominator_bound) for value in values
    )
    pairing = sum(
        (
            functional[i * 5 + j] * Q(polynomial.get((i, j), 0))
            for i in range(5)
            for j in range(5)
        ),
        Q(0),
    )
    if pairing >= 0:
        return {
            "verified": False,
            "reason": "dual_pairing_not_negative_after_rationalization",
            "denominator_bound": denominator_bound,
            "pairing_before_normalization": pairing,
        }
    scale = -Q(1) / pairing
    normalized = tuple(scale * value for value in functional)
    exact = verify_dual_certificate(polynomial, normalized)
    margins = {}
    for index, pivots in enumerate(exact["psd_pivots"]):
        margins[f"M{index}"] = min(pivots, default=Q(0))
    return {
        "verified": exact["verified"],
        "reason": "verified" if exact["verified"] else "exact_moment_psd_failed",
        "denominator_bound": denominator_bound,
        "pairing_before_normalization": pairing,
        "normalization_scale": scale,
        "functional": normalized,
        "exact_verification": exact,
        "psd_margins": margins,
    }
