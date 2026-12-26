"""Solver-free exact verifier for bivariate Bernstein/QM certificates.

All polynomial and matrix arithmetic is over fractions.Fraction.  The module
has no numerical optimization or third-party dependency.
"""
from __future__ import annotations

from fractions import Fraction
from math import comb
from typing import Sequence

Q = Fraction
Exponent = tuple[int, int]
Polynomial = dict[Exponent, Fraction]
Matrix = Sequence[Sequence[Fraction]]

Q0_BASIS: tuple[Exponent, ...] = tuple((i, j) for i in range(3) for j in range(3))
Q1_BASIS: tuple[Exponent, ...] = tuple((i, j) for i in range(2) for j in range(3))
Q2_BASIS: tuple[Exponent, ...] = tuple((i, j) for i in range(3) for j in range(2))
MATCHING_EXPONENTS: tuple[Exponent, ...] = tuple(
    (k, ell) for k in range(5) for ell in range(5)
)
BERNSTEIN_EXPONENTS: tuple[Exponent, ...] = tuple(
    (i, j) for i in range(4) for j in range(4)
)


def _clean(poly: Polynomial) -> Polynomial:
    return {e: Q(c) for e, c in poly.items() if c}


def poly_add(*polys: Polynomial) -> Polynomial:
    out: Polynomial = {}
    for poly in polys:
        for exponent, coefficient in poly.items():
            out[exponent] = out.get(exponent, Q(0)) + Q(coefficient)
    return _clean(out)


def poly_scale(poly: Polynomial, scalar: Fraction) -> Polynomial:
    scalar = Q(scalar)
    return _clean({e: scalar * Q(c) for e, c in poly.items()})


def poly_mul(left: Polynomial, right: Polynomial) -> Polynomial:
    out: Polynomial = {}
    for (i, j), a in left.items():
        for (k, ell), b in right.items():
            exponent = (i + k, j + ell)
            out[exponent] = out.get(exponent, Q(0)) + Q(a) * Q(b)
    return _clean(out)


def poly_derivative(poly: Polynomial, axis: int) -> Polynomial:
    if axis not in (0, 1):
        raise ValueError("axis must be 0 (x) or 1 (y)")
    out: Polynomial = {}
    for (i, j), coefficient in poly.items():
        exponent = (i, j)
        power = exponent[axis]
        if power:
            target = (i - 1, j) if axis == 0 else (i, j - 1)
            out[target] = Q(coefficient) * power
    return _clean(out)


def poly_evaluate(poly: Polynomial, x: Fraction, y: Fraction) -> Fraction:
    return sum(
        (Q(c) * Q(x) ** i * Q(y) ** j for (i, j), c in poly.items()),
        Q(0),
    )


def _bernstein_basis_power(i: int, degree: int) -> Polynomial:
    """Power coefficients of binomial(degree,i) t^i (1-t)^(degree-i)."""
    return {
        (i + r, 0): Q(comb(degree, i) * comb(degree - i, r) * (-1) ** r)
        for r in range(degree - i + 1)
        if comb(degree, i) * comb(degree - i, r)
    }


def control_net_to_map(
    net: Sequence[Sequence[tuple[Fraction, Fraction]]],
) -> tuple[Polynomial, Polynomial]:
    """Convert a 3x3 biquadratic Bezier control net to exact monomial maps.

    net[i][j] is the (x,y) image control point for Bernstein indices i,j.
    The resulting map is tensor degree (2,2).
    """
    if len(net) != 3 or any(len(row) != 3 for row in net):
        raise ValueError("control net must be exactly 3x3")
    coords: list[Polynomial] = [{}, {}]
    basis = [_bernstein_basis_power(i, 2) for i in range(3)]
    for i in range(3):
        for j in range(3):
            tensor_basis = poly_mul(basis[i], {
                (0, power): coefficient
                for (power, _), coefficient in basis[j].items()
            })
            for axis in (0, 1):
                coords[axis] = poly_add(
                    coords[axis],
                    poly_scale(tensor_basis, Q(net[i][j][axis])),
                )
    return coords[0], coords[1]


def determinant_polynomial(
    net: Sequence[Sequence[tuple[Fraction, Fraction]]],
) -> Polynomial:
    """Exact det(D map) for a 3x3 biquadratic Bezier control net."""
    x_map, y_map = control_net_to_map(net)
    return poly_add(
        poly_mul(poly_derivative(x_map, 0), poly_derivative(y_map, 1)),
        poly_scale(
            poly_mul(poly_derivative(x_map, 1), poly_derivative(y_map, 0)),
            Q(-1),
        ),
    )


def bernstein_coefficients_degree_3(
    polynomial: Polynomial,
) -> tuple[Fraction, ...]:
    """Return b[i,j] in i-major, j-minor order for degree-(3,3) elevation."""
    if any(i > 3 or j > 3 for i, j in polynomial):
        raise ValueError("polynomial support exceeds bidegree (3,3)")
    values: list[Fraction] = []
    for i in range(4):
        for j in range(4):
            value = Q(0)
            for k in range(i + 1):
                for ell in range(j + 1):
                    value += (
                        Q(polynomial.get((k, ell), 0))
                        * Q(comb(i, k), comb(3, k))
                        * Q(comb(j, ell), comb(3, ell))
                    )
            values.append(value)
    return tuple(values)


def bernstein_sign_check(
    polynomial: Polynomial,
) -> dict[str, object]:
    coefficients = bernstein_coefficients_degree_3(polynomial)
    return {
        "coefficients": coefficients,
        "min_coefficient": min(coefficients),
        "all_nonnegative": all(value >= 0 for value in coefficients),
        "any_negative": any(value < 0 for value in coefficients),
    }


def _gram_polynomial(
    matrix: Matrix, basis: Sequence[Exponent], multiplier: Polynomial
) -> Polynomial:
    size = len(basis)
    if len(matrix) != size or any(len(row) != size for row in matrix):
        raise ValueError(f"Gram matrix must be {size}x{size}")
    terms: list[Polynomial] = []
    for r in range(size):
        for s in range(size):
            coefficient = Q(matrix[r][s])
            if coefficient:
                i = basis[r][0] + basis[s][0]
                j = basis[r][1] + basis[s][1]
                terms.append(poly_scale({(i, j): Q(1)}, coefficient))
    return poly_mul(poly_add(*terms), multiplier)


def qm_polynomial(
    q0: Matrix, q1: Matrix, q2: Matrix
) -> Polynomial:
    """Polynomial represented by the specified box quadratic module."""
    return poly_add(
        _gram_polynomial(q0, Q0_BASIS, {(0, 0): Q(1)}),
        _gram_polynomial(q1, Q1_BASIS, {(1, 0): Q(1), (2, 0): Q(-1)}),
        _gram_polynomial(q2, Q2_BASIS, {(0, 1): Q(1), (0, 2): Q(-1)}),
    )


def matching_residual(
    polynomial: Polynomial, q0: Matrix, q1: Matrix, q2: Matrix
) -> tuple[Fraction, ...]:
    represented = qm_polynomial(q0, q1, q2)
    return tuple(
        represented.get(exponent, Q(0)) - Q(polynomial.get(exponent, 0))
        for exponent in MATCHING_EXPONENTS
    )


def _as_square_fraction_matrix(matrix: Matrix) -> list[list[Fraction]]:
    result = [[Q(value) for value in row] for row in matrix]
    if not result or any(len(row) != len(result) for row in result):
        raise ValueError("matrix must be nonempty and square")
    for i in range(len(result)):
        for j in range(i):
            if result[i][j] != result[j][i]:
                raise ValueError("matrix must be symmetric over Q")
    return result


def exact_psd_ldlt(matrix: Matrix) -> dict[str, object]:
    """Exact PSD check using symmetric positive-diagonal pivoting over Q.

    A zero pivot is accepted only when its entire remaining row/column is zero.
    This is valid for PSD matrices: a zero diagonal in a PSD matrix forces its
    corresponding row and column to vanish.
    """
    work = _as_square_fraction_matrix(matrix)
    n = len(work)
    permutation = list(range(n))
    pivots: list[Fraction] = []

    for k in range(n):
        if work[k][k] < 0:
            return {
                "is_psd": False,
                "reason": "negative_diagonal",
                "pivots": tuple(pivots),
                "failure_pivot": work[k][k],
                "failure_index": permutation[k],
                "permutation": tuple(permutation),
            }

        pivot_index = next(
            (r for r in range(k, n) if work[r][r] > 0), None
        )
        if pivot_index is None:
            nonzero = any(
                work[r][s] != 0
                for r in range(k, n)
                for s in range(k, n)
            )
            if nonzero:
                return {
                    "is_psd": False,
                    "reason": "zero_diagonal_nonzero_block",
                    "pivots": tuple(pivots),
                    "failure_pivot": Q(0),
                    "failure_index": permutation[k],
                    "permutation": tuple(permutation),
                }
            return {
                "is_psd": True,
                "reason": "zero_remainder",
                "pivots": tuple(pivots),
                "permutation": tuple(permutation),
            }

        if pivot_index != k:
            work[k], work[pivot_index] = work[pivot_index], work[k]
            for row in work:
                row[k], row[pivot_index] = row[pivot_index], row[k]
            permutation[k], permutation[pivot_index] = (
                permutation[pivot_index],
                permutation[k],
            )

        pivot = work[k][k]
        if pivot <= 0:
            raise ArithmeticError("internal pivot selection error")
        pivots.append(pivot)

        for i in range(k + 1, n):
            for j in range(i, n):
                updated = work[j][i] - work[i][k] * work[j][k] / pivot
                work[j][i] = updated
                work[i][j] = updated
        for i in range(k + 1, n):
            work[i][k] = Q(0)
            work[k][i] = Q(0)

    return {
        "is_psd": True,
        "reason": "positive_pivots",
        "pivots": tuple(pivots),
        "permutation": tuple(permutation),
    }


def verify_primal_certificate(
    polynomial: Polynomial, q0: Matrix, q1: Matrix, q2: Matrix
) -> dict[str, object]:
    psd = [
        exact_psd_ldlt(q0),
        exact_psd_ldlt(q1),
        exact_psd_ldlt(q2),
    ]
    residual = matching_residual(polynomial, q0, q1, q2)
    return {
        "verified": all(item["is_psd"] for item in psd)
        and all(value == 0 for value in residual),
        "gram_psd": tuple(item["is_psd"] for item in psd),
        "psd_pivots": tuple(item["pivots"] for item in psd),
        "psd_reasons": tuple(item["reason"] for item in psd),
        "residual": residual,
        "residual_is_zero": all(value == 0 for value in residual),
    }


def _moment(
    functional: Sequence[Fraction], i: int, j: int
) -> Fraction:
    if not (0 <= i <= 4 and 0 <= j <= 4):
        raise ValueError("moment index outside Q^25")
    return Q(functional[i * 5 + j])


def dual_moment_matrices(
    functional: Sequence[Fraction],
) -> tuple[list[list[Fraction]], list[list[Fraction]], list[list[Fraction]]]:
    if len(functional) != 25:
        raise ValueError("dual functional must have exactly 25 coordinates")

    def build(
        basis: Sequence[Exponent], generator: str
    ) -> list[list[Fraction]]:
        matrix: list[list[Fraction]] = []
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
                    raise ValueError("unknown localizing generator")
                row.append(value)
            matrix.append(row)
        return matrix

    return (
        build(Q0_BASIS, "one"),
        build(Q1_BASIS, "x(1-x)"),
        build(Q2_BASIS, "y(1-y)"),
    )


def verify_dual_certificate(
    polynomial: Polynomial, functional: Sequence[Fraction]
) -> dict[str, object]:
    if len(functional) != 25:
        raise ValueError("dual functional must have exactly 25 coordinates")
    pairing = sum(
        (
            Q(functional[i * 5 + j]) * Q(polynomial.get((i, j), 0))
            for i in range(5)
            for j in range(5)
        ),
        Q(0),
    )
    matrices = dual_moment_matrices(functional)
    psd = [exact_psd_ldlt(matrix) for matrix in matrices]
    return {
        "verified": pairing == -1 and all(item["is_psd"] for item in psd),
        "pairing": pairing,
        "normalization_is_minus_one": pairing == -1,
        "moment_psd": tuple(item["is_psd"] for item in psd),
        "psd_pivots": tuple(item["pivots"] for item in psd),
        "psd_reasons": tuple(item["reason"] for item in psd),
        "moment_matrices": tuple(tuple(tuple(row) for row in m) for m in matrices),
    }


def identity_control_net() -> tuple[tuple[tuple[Fraction, Fraction], ...], ...]:
    return tuple(
        tuple((Q(i, 2), Q(j, 2)) for j in range(3))
        for i in range(3)
    )


def folded_control_net() -> tuple[tuple[tuple[Fraction, Fraction], ...], ...]:
    """Transposed identity net: F(u,v)=(v,u), with determinant -1."""
    return tuple(
        tuple((Q(j, 2), Q(i, 2)) for j in range(3))
        for i in range(3)
    )


def box_module_boundary_polynomial() -> Polynomial:
    """x(1-x)+y(1-y), a nontrivial boundary-feasible QM element."""
    return {
        (1, 0): Q(1),
        (2, 0): Q(-1),
        (0, 1): Q(1),
        (0, 2): Q(-1),
    }


def constant_dual_functional() -> tuple[Fraction, ...]:
    """L=e_(0,0), used to separate the constant polynomial -1."""
    return (Q(1),) + (Q(0),) * 24


def evaluation_functional(
    x: Fraction, y: Fraction, scale: Fraction
) -> tuple[Fraction, ...]:
    """Moments scale*x^k*y^l, in k-major/l-minor order."""
    return tuple(
        Q(scale) * Q(x) ** k * Q(y) ** ell
        for k in range(5)
        for ell in range(5)
    )


def run_exact_self_tests() -> dict[str, object]:
    identity = determinant_polynomial(identity_control_net())
    identity_bernstein = bernstein_sign_check(identity)
    q0 = [[Q(0) for _ in Q0_BASIS] for _ in Q0_BASIS]
    q1 = [[Q(0) for _ in Q1_BASIS] for _ in Q1_BASIS]
    q2 = [[Q(0) for _ in Q2_BASIS] for _ in Q2_BASIS]
    q0[0][0] = Q(1)
    primal_identity = verify_primal_certificate(identity, q0, q1, q2)

    folded = determinant_polynomial(folded_control_net())
    folded_bernstein = bernstein_sign_check(folded)
    dual = verify_dual_certificate(folded, constant_dual_functional())

    boundary = box_module_boundary_polynomial()
    boundary_bernstein = bernstein_sign_check(boundary)
    boundary_q0 = [[Q(0) for _ in Q0_BASIS] for _ in Q0_BASIS]
    boundary_q1 = [[Q(0) for _ in Q1_BASIS] for _ in Q1_BASIS]
    boundary_q2 = [[Q(0) for _ in Q2_BASIS] for _ in Q2_BASIS]
    boundary_q1[0][0] = Q(1)
    boundary_q2[0][0] = Q(1)
    primal_boundary = verify_primal_certificate(
        boundary, boundary_q0, boundary_q1, boundary_q2
    )
    expected_boundary = tuple(
        Q(0) if index in (0, 3) else Q(1, 3)
        for index in range(4)
    )
    expected_boundary_bernstein = tuple(
        expected_boundary[i] + expected_boundary[j]
        for i in range(4)
        for j in range(4)
    )

    checks = {
        "identity_polynomial_is_one": identity == {(0, 0): Q(1)},
        "identity_bernstein_coefficients_are_one": identity_bernstein[
            "coefficients"
        ] == (Q(1),) * 16,
        "identity_bernstein_nonnegative": identity_bernstein[
            "all_nonnegative"
        ],
        "identity_primal_certificate_verified": primal_identity["verified"],
        "folded_polynomial_is_minus_one": folded == {(0, 0): Q(-1)},
        "folded_bernstein_coefficients_are_minus_one": folded_bernstein[
            "coefficients"
        ] == (Q(-1),) * 16,
        "folded_bernstein_has_negative": folded_bernstein["any_negative"],
        "hand_built_dual_functional_is_e00": constant_dual_functional()
        == (Q(1),) + (Q(0),) * 24,
        "hand_built_dual_certificate_verified": dual["verified"],
        "dual_pairing_is_minus_one": dual["pairing"] == Q(-1),
        "dual_M0_is_constant_coordinate_projector": dual["moment_matrices"][0]
        == tuple(
            tuple(Q(1) if i == 0 and j == 0 else Q(0) for j in range(9))
            for i in range(9)
        ),
        "dual_localizing_matrices_are_zero": dual["moment_matrices"][1:]
        == (
            tuple(tuple(Q(0) for _ in range(6)) for _ in range(6)),
            tuple(tuple(Q(0) for _ in range(6)) for _ in range(6)),
        ),
        "boundary_polynomial_exact": boundary
        == {
            (1, 0): Q(1),
            (2, 0): Q(-1),
            (0, 1): Q(1),
            (0, 2): Q(-1),
        },
        "boundary_bernstein_coefficients_exact": (
            boundary_bernstein["coefficients"] == expected_boundary_bernstein
        ),
        "boundary_bernstein_minimum_zero": (
            boundary_bernstein["min_coefficient"] == Q(0)
        ),
        "boundary_bernstein_maximum_two_thirds": (
            max(boundary_bernstein["coefficients"]) == Q(2, 3)
        ),
        "boundary_bernstein_nonnegative": boundary_bernstein[
            "all_nonnegative"
        ],
        "boundary_primal_certificate_verified": primal_boundary["verified"],
        "boundary_primal_residual_zero": primal_boundary["residual"]
        == (Q(0),) * 25,
    }
    return {
        "all_pass": all(checks.values()),
        "checks": checks,
        "identity": {
            "polynomial": identity,
            "bernstein_coefficients": identity_bernstein["coefficients"],
            "primal": primal_identity,
        },
        "folded": {
            "polynomial": folded,
            "bernstein_coefficients": folded_bernstein["coefficients"],
            "dual": dual,
        },
        "box_module_boundary": {
            "polynomial": boundary,
            "bernstein_coefficients": boundary_bernstein["coefficients"],
            "primal": primal_boundary,
        },
    }


def _exact_nullspace(matrix: Matrix) -> tuple[tuple[Fraction, ...], ...]:
    """Return a rational basis for the right kernel of a rectangular matrix."""
    work = [[Q(value) for value in row] for row in matrix]
    if not work:
        return ()
    ncols = len(work[0])
    if any(len(row) != ncols for row in work):
        raise ValueError("matrix rows must have equal length")
    pivot_columns = []
    pivot_row = 0
    for col in range(ncols):
        selected = next((r for r in range(pivot_row, len(work))
                         if work[r][col] != 0), None)
        if selected is None:
            continue
        work[pivot_row], work[selected] = work[selected], work[pivot_row]
        pivot = work[pivot_row][col]
        work[pivot_row] = [value / pivot for value in work[pivot_row]]
        for row in range(len(work)):
            if row == pivot_row:
                continue
            factor = work[row][col]
            if factor:
                work[row] = [
                    a - factor * b
                    for a, b in zip(work[row], work[pivot_row])
                ]
        pivot_columns.append(col)
        pivot_row += 1
        if pivot_row == len(work):
            break
    free_columns = [col for col in range(ncols) if col not in pivot_columns]
    basis = []
    for free in free_columns:
        vector = [Q(0)] * ncols
        vector[free] = Q(1)
        for row, pivot_col in enumerate(pivot_columns):
            vector[pivot_col] = -work[row][free]
        basis.append(tuple(vector))
    return tuple(basis)


def verify_exposing_functional(
    polynomial: Polynomial, functional: Sequence[Fraction]
) -> dict[str, object]:
    """Verify an exact facial-reduction witness for one primal RHS.

    Pairing zero and PSD of all three full moment matrices imply that every
    feasible Gram matrix has range contained in the corresponding moment
    matrix kernel. The returned rational kernel bases are therefore safe
    sample-specific reduced-face coordinates.
    """
    if len(functional) != 25:
        raise ValueError("exposing functional must have exactly 25 coordinates")
    values = tuple(Q(value) for value in functional)
    pairing = sum(
        (Q(coefficient) * _moment(values, i, j)
         for (i, j), coefficient in polynomial.items()),
        Q(0),
    )
    moments = dual_moment_matrices(values)
    psd = tuple(exact_psd_ldlt(matrix) for matrix in moments)
    kernels = tuple(_exact_nullspace(matrix) for matrix in moments)
    verified = pairing == 0 and all(item["is_psd"] for item in psd)
    return {
        "verified": verified,
        "pairing": pairing,
        "moment_psd": tuple(item["is_psd"] for item in psd),
        "moment_ranks": tuple(len(matrix) - len(kernel)
                              for matrix, kernel in zip(moments, kernels)),
        "moment_matrices": tuple(tuple(tuple(row) for row in matrix)
                                 for matrix in moments),
        "kernel_bases": kernels,
        "reason": "verified_exposing_functional" if verified
                  else "pairing_or_moment_psd_failed",
    }
