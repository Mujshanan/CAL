"""Reduced (2,2) box quadratic-module map and exact recovery.

The full verifier remains the independent reference.  This module works on the
exposed 4x4 Gram face and embeds exact certificates back into the full bases.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Sequence

from experiments.ffd_bivariate_sdp.exact_verifier import (
    MATCHING_EXPONENTS, Q0_BASIS, Q1_BASIS, Q2_BASIS,
    Polynomial, exact_psd_ldlt, poly_mul, verify_primal_certificate,
)

Q = Fraction
REDUCED_BASIS = ((0, 0), (0, 1), (1, 0), (1, 1))
FULL_BASES = (Q0_BASIS, Q1_BASIS, Q2_BASIS)
REDUCED_FULL_INDICES = (
    (0, 1, 3, 4),  # Q0: (00),(01),(10),(11)
    (0, 1, 3, 4),  # Q1
    (0, 1, 2, 3),  # Q2
)
BLOCKS = ("q0", "q1", "q2")
UPPER_PAIRS = tuple((i, j) for i in range(4) for j in range(i, 4))
EXPECTED_ZERO_ROWS = ((3, 3), (3, 4), (4, 3), (4, 4))


def variable_layout():
    return tuple((tag, i, j) for tag in BLOCKS for i, j in UPPER_PAIRS)


def _column_polynomial(tag: str, i: int, j: int) -> Polynomial:
    u, v = REDUCED_BASIS[i], REDUCED_BASIS[j]
    exponent = (u[0] + v[0], u[1] + v[1])
    scale = Q(1) if i == j else Q(2)
    gram = {exponent: scale}
    if tag == "q0":
        return gram
    if tag == "q1":
        return poly_mul(gram, {(1, 0): Q(1), (2, 0): Q(-1)})
    if tag == "q2":
        return poly_mul(gram, {(0, 1): Q(1), (0, 2): Q(-1)})
    raise ValueError("unknown Gram block")


def matching_matrix():
    columns = [_column_polynomial(*item) for item in variable_layout()]
    return tuple(tuple(column.get(e, Q(0)) for column in columns)
                 for e in MATCHING_EXPONENTS)


def _rref_pivots(matrix: Sequence[Sequence[Fraction]]):
    work = [[Q(v) for v in row] for row in matrix]
    rows, cols = len(work), len(work[0])
    pivots, pivot_row = [], 0
    for col in range(cols):
        selected = next((r for r in range(pivot_row, rows) if work[r][col]), None)
        if selected is None:
            continue
        work[pivot_row], work[selected] = work[selected], work[pivot_row]
        pivot = work[pivot_row][col]
        work[pivot_row] = [v / pivot for v in work[pivot_row]]
        for r in range(rows):
            if r != pivot_row and work[r][col]:
                factor = work[r][col]
                work[r] = [work[r][c] - factor * work[pivot_row][c]
                           for c in range(cols)]
        pivots.append(col)
        pivot_row += 1
        if pivot_row == rows:
            break
    return tuple(pivots)


def _solve_square(matrix, rhs):
    n = len(matrix)
    work = [[Q(v) for v in matrix[i]] + [Q(rhs[i])] for i in range(n)]
    for col in range(n):
        pivot_row = next((r for r in range(col, n) if work[r][col]), None)
        if pivot_row is None:
            raise ValueError("singular pivot system")
        work[col], work[pivot_row] = work[pivot_row], work[col]
        pivot = work[col][col]
        work[col] = [v / pivot for v in work[col]]
        for r in range(n):
            if r != col and work[r][col]:
                factor = work[r][col]
                work[r] = [work[r][c] - factor * work[col][c]
                           for c in range(n + 1)]
    return tuple(work[i][-1] for i in range(n))


def _candidate_vector(grams, denominator_bound):
    values = []
    for tag, i, j in variable_layout():
        matrix = grams[BLOCKS.index(tag)]
        value = (float(matrix[i][j]) + float(matrix[j][i])) / 2
        if not value == value or value in (float("inf"), float("-inf")):
            raise ValueError("non-finite solver Gram entry")
        values.append(Q(value).limit_denominator(denominator_bound))
    return tuple(values)


def _rebuild_reduced(vector):
    matrices = [[[Q(0) for _ in range(4)] for _ in range(4)] for _ in range(3)]
    for value, (tag, i, j) in zip(vector, variable_layout()):
        block = BLOCKS.index(tag)
        matrices[block][i][j] = Q(value)
        matrices[block][j][i] = Q(value)
    return tuple(matrices)


def embed_full(reduced_grams):
    full = []
    for small, size, indices in zip(reduced_grams, (9, 6, 6), REDUCED_FULL_INDICES):
        matrix = [[Q(0) for _ in range(size)] for _ in range(size)]
        for i, fi in enumerate(indices):
            for j, fj in enumerate(indices):
                matrix[fi][fj] = Q(small[i][j])
        full.append(matrix)
    return tuple(full)


def zero_row_indices(matrix=None):
    matrix = matching_matrix() if matrix is None else matrix
    return tuple(MATCHING_EXPONENTS[r] for r in range(25)
                 if all(value == 0 for value in matrix[r]))


def matching_rank(matrix=None):
    return len(_rref_pivots(matching_matrix() if matrix is None else matrix))


def check_structure():
    matrix = matching_matrix()
    pivots = _rref_pivots(matrix)
    zeros = zero_row_indices(matrix)
    assert len(variable_layout()) == 30
    assert len(pivots) == 21
    assert len(variable_layout()) - len(pivots) == 9
    assert zeros == EXPECTED_ZERO_ROWS
    assert all(abs(v) <= 2 for row in matrix for v in row)
    return {"variables": 30, "rank": len(pivots), "nullity": 9,
            "zero_rows": zeros, "deleted_rows": 9}


def rationalize_primal(polynomial: Polynomial, solver_grams,
                       denominator_bound: int = 10**12):
    """Pin rational free coordinates and solve the 21 pivot coordinates over Q.

    If rounding puts a candidate just outside the PSD cone, a recorded exact
    rational lift is applied only to free diagonal coordinates before the
    pivot system is solved again. Every returned identity is exact.
    """
    if denominator_bound <= 0:
        raise ValueError("denominator_bound must be positive")
    matrix = matching_matrix()
    pivots = _rref_pivots(matrix)
    if len(pivots) != 21:
        return {"verified": False, "reason": "unexpected_matching_rank"}
    free = tuple(i for i in range(30) if i not in pivots)
    diagonal_free = tuple(i for i in free if variable_layout()[i][1] == variable_layout()[i][2])
    rounded = _candidate_vector(solver_grams, denominator_bound)
    zero_rows = tuple(MATCHING_EXPONENTS.index(e) for e in EXPECTED_ZERO_ROWS)
    inconsistent = tuple(MATCHING_EXPONENTS[r] for r in zero_rows
                         if Q(polynomial.get(MATCHING_EXPONENTS[r], 0)) != 0)
    if inconsistent:
        return {"verified": False, "reason": "zero_row_rhs_inconsistent",
                "wiring_error_rows": inconsistent}
    pivot_rows = tuple(r for r in range(25) if any(matrix[r][c] for c in pivots))
    square = [[matrix[r][c] for c in pivots] for r in pivot_rows]
    if len(pivot_rows) != 21:
        return {"verified": False, "reason": "unexpected_nonzero_row_count"}
    levels = (Q(0), Q(1, 10**14), Q(1, 10**12), Q(1, 10**10),
              Q(1, 10**8), Q(1, 10**6))
    attempts = []
    selected = None
    for lift in levels:
        pinned = list(rounded)
        for index in diagonal_free:
            pinned[index] += lift
        rhs = []
        for row in pivot_rows:
            exponent = MATCHING_EXPONENTS[row]
            target = Q(polynomial.get(exponent, 0))
            rhs.append(target - sum((matrix[row][j] * pinned[j] for j in free), Q(0)))
        pivot_values = _solve_square(square, rhs)
        repaired = list(pinned)
        for col, value in zip(pivots, pivot_values):
            repaired[col] = value
        reduced = _rebuild_reduced(repaired)
        full = embed_full(reduced)
        exact = verify_primal_certificate(polynomial, *full)
        residual = tuple(
            sum((matrix[r][col] * repaired[col] for col in range(30)), Q(0))
            - Q(polynomial.get(exponent, 0))
            for r, exponent in enumerate(MATCHING_EXPONENTS)
        )
        psd = tuple(exact_psd_ldlt(q) for q in reduced)
        verified = (all(v == 0 for v in residual)
                    and all(item["is_psd"] for item in psd)
                    and exact["verified"])
        failures = {
            f"Q{i}": item.get("failure_pivot")
            for i, item in enumerate(psd) if not item["is_psd"]
        }
        attempts.append({"diagonal_free_lift": lift, "verified": verified,
                         "psd_failure_pivots": failures})
        selected = {
            "verified": verified,
            "reason": "verified" if verified else "exact_identity_or_psd_failed",
            "matching_rank": len(pivots),
            "nullity": len(free),
            "free_columns": free,
            "diagonal_free_columns": diagonal_free,
            "diagonal_regularization": lift,
            "regularization_attempts": tuple(attempts),
            "gram_matrices_reduced": reduced,
            "gram_matrices": full,
            "residual": residual,
            "residual_is_zero": all(v == 0 for v in residual),
            "gram_psd": tuple(item["is_psd"] for item in psd),
            "psd_pivots": tuple(item["pivots"] for item in psd),
            "psd_margins": {
                f"Q{i}": (item.get("failure_pivot") if not item["is_psd"]
                         else min(item["pivots"], default=Q(0)))
                for i, item in enumerate(psd)
            },
            "psd_failure_pivots": failures,
            "exact_verification": exact,
        }
        if verified:
            break
    return selected

def reduced_dual_moment_matrices(functional):
    from experiments.ffd_bivariate_sdp.exact_verifier import dual_moment_matrices
    full = dual_moment_matrices(functional)
    return tuple(
        [[full[b][i][j] for j in indices] for i in indices]
        for b, indices in enumerate(REDUCED_FULL_INDICES)
    )


def verify_reduced_dual(polynomial, functional):
    if len(functional) != 25:
        raise ValueError("dual functional must have 25 coordinates")
    pairing = sum((Q(functional[k * 5 + ell]) * Q(polynomial.get((k, ell), 0))
                   for k in range(5) for ell in range(5)), Q(0))
    matrices = reduced_dual_moment_matrices(functional)
    psd = tuple(exact_psd_ldlt(matrix) for matrix in matrices)
    return {"verified": pairing == -1 and all(item["is_psd"] for item in psd),
            "pairing": pairing,
            "moment_psd": tuple(item["is_psd"] for item in psd),
            "moment_matrices": tuple(tuple(tuple(row) for row in m) for m in matrices)}


def rationalize_reduced_dual(polynomial: Polynomial, values,
                             denominator_bound: int = 10**12):
    if len(values) != 25:
        raise ValueError("dual candidate must have 25 values")
    functional = tuple(
        Q(float(value)).limit_denominator(denominator_bound) for value in values
    )
    pairing = sum((functional[k * 5 + ell] * Q(polynomial.get((k, ell), 0))
                   for k in range(5) for ell in range(5)), Q(0))
    if pairing >= 0:
        return {"verified": False, "reason": "dual_pairing_not_negative"}
    normalized = tuple((-Q(1) / pairing) * value for value in functional)
    exact = verify_reduced_dual(polynomial, normalized)
    psd = tuple(exact_psd_ldlt(m) for m in exact["moment_matrices"])
    return {
        "verified": exact["verified"],
        "reason": "verified" if exact["verified"] else "reduced_moment_psd_failed",
        "functional": normalized,
        "exact_verification": exact,
        "psd_margins": {f"M{i}": min(item["pivots"], default=Q(0))
                        for i, item in enumerate(psd)},
    }
