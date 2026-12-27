"""Exact interval and rational verification of Family B anchor-tangent bounds.

Run from the repository root:
  python experiments/ffd_sos_certificate/anchor_tangent_certificates.py \
      --json experiments/ffd_sos_certificate/results/anchor_tangent_certificates.json

This certifies only the stated discrete Q4 model. It does not certify a
continuum limit, nonlinear geometric-stiffness lift, or Kantorovich output bound.
"""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

import mpmath as mp

IV = mp.iv
NY = 2
L = Fraction(4)
H = Fraction(1)
D_RAT = (
    (Fraction(100, 91), Fraction(30, 91), Fraction(0)),
    (Fraction(30, 91), Fraction(100, 91), Fraction(0)),
    (Fraction(0), Fraction(0), Fraction(35, 91)),
)
D_IV = tuple(tuple(None for _ in range(3)) for _ in range(3))
FAMILIES = ("camber+thick", "camber+camber2", "camber+thick2")
VERTICES = ((-1, -1), (-1, 1), (1, -1), (1, 1))
FULL_BETA = {
    "camber+thick": Fraction(60),
    "camber+camber2": Fraction(70),
    "camber+thick2": Fraction(55),
}
SMALL_BOX = {
    ("camber+thick", 4): (Fraction(3, 10), Fraction(2)),
    ("camber+thick", 8): (Fraction(1, 5), Fraction(11, 5)),
    ("camber+thick", 16): (Fraction(1, 5), Fraction(11, 5)),
    ("camber+camber2", 4): (Fraction(1, 5), Fraction(13, 5)),
    ("camber+camber2", 8): (Fraction(1, 20), Fraction(5, 2)),
    ("camber+camber2", 16): (Fraction(1, 30), Fraction(13, 5)),
    ("camber+thick2", 4): (Fraction(3, 10), Fraction(2)),
    ("camber+thick2", 8): (Fraction(1, 5), Fraction(11, 5)),
    # 0.20 is too large for this mesh; 0.19 is the verified rational bound.
    ("camber+thick2", 16): (Fraction(19, 100), Fraction(11, 5)),
}

NEGATIVE_WITNESSES = {
    "camber+thick": {
        "vertex": (1, -1),
        "x": (
            "-0.51280944", "-0.69966411", "0.07902770", "-0.64365317",
            "0.78164572", "-0.69188485", "-1.00423511", "-2.59392504",
            "0.23353115", "-2.55576634", "1.46844514", "-2.59545805",
            "-1.73855284", "-5.54659750", "0.05196185", "-5.52615891",
            "1.78441015", "-5.55836366", "-2.60793661", "-9.21265036",
            "-0.53237624", "-9.20998598", "1.47331789", "-9.22526198",
        ),
    },
    "camber+camber2": {
        "vertex": (-1, 1),
        "x": (
            "-0.69057697", "-0.63631038", "-0.03894208", "-0.58441239",
            "0.53183780", "-0.63914226", "-1.42406158", "-2.42992108",
            "-0.22229690", "-2.39019423", "0.95237716", "-2.43094435",
            "-1.88220783", "-5.32769410", "-0.18606583", "-5.29750462",
            "1.54566233", "-5.32718677", "-1.50371686", "-9.01979639",
            "0.45248819", "-9.00786320", "2.47103299", "-9.01923445",
        ),
    },
    "camber+thick2": {
        "vertex": (1, -1),
        "x": (
            "0.47905183", "0.63786970", "-0.07239696", "0.58404421",
            "-0.72225533", "0.63252100", "0.95271971", "2.47100142",
            "-0.22028029", "2.43164998", "-1.38732566", "2.47112100",
            "1.70479015", "5.46058694", "-0.03451090", "5.43226195",
            "-1.71042760", "5.45733999", "2.63230312", "9.24444477",
            "0.57293416", "9.22947501", "-1.40403658", "9.23211692",
        ),
    },
}


def q(value) -> Fraction:
    if isinstance(value, Fraction):
        return value
    return Fraction(str(value))


def ivq(value):
    value = q(value)
    return IV.mpf(value.numerator) / value.denominator


def _mpf_fraction(raw) -> Fraction:
    sign, man, exp, _ = raw
    if exp >= 0:
        value = Fraction(man * (2 ** exp))
    else:
        value = Fraction(man, 2 ** (-exp))
    return -value if sign else value


def interval_bounds(value):
    lo, hi = value._mpi_
    return _mpf_fraction(lo), _mpf_fraction(hi)


def _ceil_fraction(value: Fraction) -> int:
    return (value.numerator + value.denominator - 1) // value.denominator


def _bareiss_positive_definite(matrix):
    """Exact no-pivot Bareiss test; positive pivots prove symmetric PD."""
    n = len(matrix)
    work = [row[:] for row in matrix]
    previous = 1
    pivots = []
    for k in range(n - 1):
        pivot = work[k][k]
        if pivot <= 0:
            return False, pivot
        pivots.append(pivot)
        for i in range(k + 1, n):
            for j in range(k + 1, n):
                numerator = work[i][j] * pivot - work[i][k] * work[k][j]
                if numerator % previous:
                    raise ArithmeticError("Bareiss division was not exact")
                work[i][j] = numerator // previous
        for i in range(k + 1, n):
            work[i][k] = 0
        previous = pivot
    final = work[n - 1][n - 1]
    if final <= 0:
        return False, final
    pivots.append(final)
    return True, min(pivots)


def certify_interval_pd(interval_matrix, decimal_scale=10**12):
    """Turn an interval matrix into an exact rational PD witness.

    Every symmetric entry is rounded to the common rational grid. The exact
    maximum entry error is computed against both outward interval endpoints.
    Since ||E||_2 <= ||E||_F <= n*max_entry_error, subtracting that amount
    from the diagonal is a valid Loewner correction. Bareiss then verifies
    the resulting integer matrix exactly.
    """
    n = len(interval_matrix)
    A = [[0] * n for _ in range(n)]
    max_error = Fraction(0)

    for i in range(n):
        for j in range(n):
            lo, hi = interval_bounds(interval_matrix[i][j])
            midpoint = (lo + hi) / 2
            A[i][j] = round(midpoint * decimal_scale)

    # Force exact symmetry on the rational midpoint matrix.
    for i in range(n):
        for j in range(i):
            average = Fraction(A[i][j] + A[j][i], 2)
            entry = round(average)
            A[i][j] = A[j][i] = entry

    for i in range(n):
        for j in range(n):
            lo, hi = interval_bounds(interval_matrix[i][j])
            rational_entry = Fraction(A[i][j], decimal_scale)
            max_error = max(
                max_error,
                abs(rational_entry - lo),
                abs(hi - rational_entry),
            )

    diagonal_allowance = _ceil_fraction(n * max_error * decimal_scale)
    for i in range(n):
        A[i][i] -= diagonal_allowance

    ok, minimum_pivot = _bareiss_positive_definite(A)
    return {
        "positive_definite": ok,
        "minimum_bareiss_pivot": minimum_pivot,
        "diagonal_allowance_scaled": diagonal_allowance,
        "entry_error_bound": max_error,
    }


def _geometry_y(family, mu0, mu1, t, e):
    st = IV.sin(IV.pi * t)
    if family == "camber+thick":
        return e * ivq(H) * (1 + mu1 * (1 - 2 * t)) + mu0 * st
    if family == "camber+camber2":
        return e * ivq(H) + mu0 * st + mu1 * IV.sin(2 * IV.pi * t)
    if family == "camber+thick2":
        return e * ivq(H) * (1 + mu1 * st) + mu0 * st
    raise ValueError(f"unknown family: {family}")


def interval_fdata(nx, family, halfwidths, z):
    """Outward interval Q4 data: (element dofs, F=det(J)B, det(J))."""
    ny = NY
    ndof = 2 * (nx + 1) * (ny + 1)

    def nid(i, j):
        return i * (ny + 1) + j

    mu0 = ivq(halfwidths[0]) * ivq(z[0])
    mu1 = ivq(halfwidths[1]) * ivq(z[1])
    coordinates = []
    for i in range(nx + 1):
        t = ivq(Fraction(i, nx))
        for j in range(ny + 1):
            e = ivq(Fraction(j, ny) - Fraction(1, 2))
            y = _geometry_y(family, mu0, mu1, t, e)
            coordinates.append((ivq(L) * t, y))

    gauss = 1 / IV.sqrt(3)
    result = []
    for i in range(nx):
        for j in range(ny):
            nodes = (
                nid(i, j), nid(i + 1, j),
                nid(i + 1, j + 1), nid(i, j + 1),
            )
            dofs = [d for node in nodes for d in (2 * node, 2 * node + 1)]
            X = [[coordinates[node][0], coordinates[node][1]] for node in nodes]
            for xi in (-gauss, gauss):
                for eta in (-gauss, gauss):
                    dN = (
                        (-(1 - eta) / 4, (1 - eta) / 4,
                         (1 + eta) / 4, -(1 + eta) / 4),
                        (-(1 - xi) / 4, -(1 + xi) / 4,
                         (1 + xi) / 4, (1 - xi) / 4),
                    )
                    J = tuple(
                        tuple(sum(dN[r][k] * X[k][c] for k in range(4))
                              for c in range(2))
                        for r in range(2)
                    )
                    det = J[0][0] * J[1][1] - J[0][1] * J[1][0]
                    if interval_bounds(det)[0] <= 0:
                        raise ArithmeticError("nonpositive interval Jacobian")
                    adj = ((J[1][1], -J[0][1]), (-J[1][0], J[0][0]))
                    G = tuple(
                        tuple(sum(adj[r][k] * dN[k][a] for k in range(2))
                              for a in range(4))
                        for r in range(2)
                    )
                    F = [[ivq(0) for _ in range(8)] for _ in range(3)]
                    for a in range(4):
                        F[0][2 * a] = G[0][a]
                        F[1][2 * a + 1] = G[1][a]
                        F[2][2 * a] = G[1][a]
                        F[2][2 * a + 1] = G[0][a]
                    result.append((dofs, F, det))
    return result


def _assemble_K(data, free):
    n = len(free)
    index = {d: i for i, d in enumerate(free)}
    K = [[ivq(0) for _ in range(n)] for _ in range(n)]
    for dofs, F, det in data:
        for a in range(8):
            ia = index.get(dofs[a])
            if ia is None:
                continue
            for b in range(8):
                ib = index.get(dofs[b])
                if ib is None:
                    continue
                value = sum(
                    F[r][a] * ivq(D_RAT[r][s]) * F[s][b]
                    for r in range(3) for s in range(3)
                ) / det
                K[ia][ib] += value
    return K


def _coefficient_data(nx, family, halfwidths):
    base = interval_fdata(nx, family, halfwidths, (0, 0))
    xaxis = interval_fdata(nx, family, halfwidths, (1, 0))
    yaxis = interval_fdata(nx, family, halfwidths, (0, 1))
    coefficients = []
    for base_q, x_q, y_q in zip(base, xaxis, yaxis):
        dofs, F0, d0 = base_q
        _, Fx, dx = x_q
        _, Fy, dy = y_q
        F1 = [[Fx[r][c] - F0[r][c] for c in range(8)] for r in range(3)]
        F2 = [[Fy[r][c] - F0[r][c] for c in range(8)] for r in range(3)]
        coefficients.append((
            dofs, F0, F1, F2, d0, dx - d0, dy - d0
        ))
    return coefficients


def _precompute_gram_blocks(coefficients):
    C = IV.matrix([[ivq(x) for x in row] for row in D_RAT])
    blocks = []
    for dofs, F0, F1, F2, d0, d1, d2 in coefficients:
        F = [IV.matrix(F0), IV.matrix(F1), IV.matrix(F2)]
        M = [[F[i].T * C * F[j] for j in range(3)] for i in range(3)]
        blocks.append((dofs, M, d0, d1, d2))
    return blocks


def _tangent_affine_coefficients(blocks, anchor, free):
    """Return A0,A1,A2 such that T_anchor(p)=A0+p0*A1+p1*A2."""
    n = len(free)
    index = {d: i for i, d in enumerate(free)}
    A = [[[ivq(0) for _ in range(n)] for _ in range(n)] for _ in range(3)]
    c0, c1 = ivq(anchor[0]), ivq(anchor[1])
    cs = (ivq(1), c0, c1)

    for dofs, M, d0, d1, d2 in blocks:
        dc = d0 + c0 * d1 + c1 * d2
        for a in range(8):
            ia = index.get(dofs[a])
            if ia is None:
                continue
            for b in range(8):
                ib = index.get(dofs[b])
                if ib is None:
                    continue
                H = sum(
                    cs[i] * cs[j] * M[i][j][a, b]
                    for i in range(3) for j in range(3)
                )
                for k, dk in enumerate((d0, d1, d2)):
                    G = sum(
                        cs[i] * (M[i][k][a, b] + M[k][i][a, b])
                        for i in range(3)
                    )
                    A[k][ia][ib] += G / dc - dk * H / (dc * dc)
    return A


def _evaluate_tangent(A, parameter):
    p0, p1 = ivq(parameter[0]), ivq(parameter[1])
    return [
        [A[0][i][j] + p0 * A[1][i][j] + p1 * A[2][i][j]
         for j in range(len(A[0]))]
        for i in range(len(A[0]))
    ]


def _matrix_difference(A, B, scale_a=Fraction(1), scale_b=Fraction(1)):
    n = len(A)
    return [
        [ivq(scale_a) * A[i][j] - ivq(scale_b) * B[i][j]
         for j in range(n)]
        for i in range(n)
    ]


def _quadratic_form(M, vector):
    x = [ivq(v) for v in vector]
    return sum(
        x[i] * M[i][j] * x[j]
        for i in range(len(x)) for j in range(len(x))
    )


def verify_negative_witnesses():
    output = {}
    for family, witness in NEGATIVE_WITNESSES.items():
        nx = 4
        halfwidths = (Fraction(3, 2), Fraction(3, 10))
        free = list(range(2 * (NY + 1), 2 * (nx + 1) * (NY + 1)))
        coefficients = _coefficient_data(nx, family, halfwidths)
        blocks = _precompute_gram_blocks(coefficients)
        K0 = _assemble_K(interval_fdata(nx, family, halfwidths, (0, 0)), free)
        A = _tangent_affine_coefficients(blocks, (0, 0), free)
        T = _evaluate_tangent(A, witness["vertex"])
        qT = _quadratic_form(T, witness["x"])
        qK = _quadratic_form(K0, witness["x"])
        tlo, thi = interval_bounds(qT)
        klo, khi = interval_bounds(qK)
        if not (thi < 0 and klo > 0):
            raise AssertionError(f"negative tangent witness failed: {family}")
        output[family] = {
            "vertex": list(witness["vertex"]),
            "x": list(witness["x"]),
            "xT_T_x_interval": [str(tlo), str(thi)],
            "xT_K0_x_interval": [str(klo), str(khi)],
        }
    return output


def verify_determinants():
    result = {}
    halfwidths = (Fraction(3, 2), Fraction(3, 10))
    for family in FAMILIES:
        low = None
        for z1 in (-1, 1):
            data = interval_fdata(4, family, halfwidths, (0, z1))
            for _, _, det in data:
                lo, _ = interval_bounds(det)
                low = lo if low is None else min(low, lo)
        # Structural check: det is independent of z0 for all three families.
        d0 = interval_fdata(4, family, halfwidths, (0, 0))
        dx = interval_fdata(4, family, halfwidths, (1, 0))
        for a, b in zip(d0, dx):
            lo, hi = interval_bounds(b[2] - a[2])
            if not (lo <= 0 <= hi):
                raise AssertionError(f"determinant depends on z0: {family}")
        if low is None or low <= 0:
            raise AssertionError(f"determinant positivity failed: {family}")
        result[family] = str(low)
    return result


def verify_full_box_upper():
    result = {}
    halfwidths = (Fraction(3, 2), Fraction(3, 10))
    nx = 4
    free = list(range(2 * (NY + 1), 2 * (nx + 1) * (NY + 1)))
    for family in FAMILIES:
        K0 = _assemble_K(interval_fdata(nx, family, halfwidths, (0, 0)), free)
        k0_proof = certify_interval_pd(K0)
        if not k0_proof["positive_definite"]:
            raise AssertionError(f"K0 is not certified PD: {family}")
        beta = FULL_BETA[family]
        pivots = []
        for vertex in VERTICES:
            Kv = _assemble_K(interval_fdata(nx, family, halfwidths, vertex), free)
            proof = certify_interval_pd(_matrix_difference(
                K0, Kv, scale_a=beta, scale_b=1
            ))
            if not proof["positive_definite"]:
                raise AssertionError(f"full-box upper bound failed: {family}, {vertex}")
            pivots.append(proof["minimum_bareiss_pivot"])
        result[family] = {
            "beta": str(beta),
            "minimum_bareiss_pivot": str(min(pivots)),
            "K0_minimum_bareiss_pivot": str(k0_proof["minimum_bareiss_pivot"]),
        }
    return result


def verify_small_box():
    result = []
    halfwidths = (Fraction(15, 100), Fraction(3, 100))
    nx_values = (4, 8, 16)
    for family in FAMILIES:
        for nx in nx_values:
            alpha, beta = SMALL_BOX[(family, nx)]
            free = list(range(2 * (NY + 1), 2 * (nx + 1) * (NY + 1)))
            coefficients = _coefficient_data(nx, family, halfwidths)
            blocks = _precompute_gram_blocks(coefficients)
            K0 = _assemble_K(interval_fdata(nx, family, halfwidths, (0, 0)), free)
            k0_proof = certify_interval_pd(K0)
            if not k0_proof["positive_definite"]:
                raise AssertionError(f"small-box K0 failed: {family}, {nx}")
            A = _tangent_affine_coefficients(blocks, (0, 0), free)
            lower_pivots, upper_pivots = [], []
            for vertex in VERTICES:
                Tv = _evaluate_tangent(A, vertex)
                lower = certify_interval_pd(_matrix_difference(
                    Tv, K0, scale_a=1, scale_b=alpha
                ))
                Kv = _assemble_K(interval_fdata(nx, family, halfwidths, vertex), free)
                upper = certify_interval_pd(_matrix_difference(
                    K0, Kv, scale_a=beta, scale_b=1
                ))
                if not lower["positive_definite"] or not upper["positive_definite"]:
                    raise AssertionError(
                        f"small-box two-sided certificate failed: {family}, {nx}, {vertex}"
                    )
                lower_pivots.append(lower["minimum_bareiss_pivot"])
                upper_pivots.append(upper["minimum_bareiss_pivot"])
            result.append({
                "family": family,
                "mesh": f"{nx}x2",
                "alpha": str(alpha),
                "beta": str(beta),
                "minimum_lower_bareiss_pivot": str(min(lower_pivots)),
                "minimum_upper_bareiss_pivot": str(min(upper_pivots)),
                "K0_minimum_bareiss_pivot": str(k0_proof["minimum_bareiss_pivot"]),
            })
    return result


def _check_atlas_cell(blocks, K0, free, i, j, sub, alpha):
    center = (
        Fraction(2 * i + 1 - sub, sub),
        Fraction(2 * j + 1 - sub, sub),
    )
    A = _tangent_affine_coefficients(blocks, center, free)
    pivots = []
    for sx, sy in VERTICES:
        vertex = (
            Fraction(2 * i + (sx + 1) - sub, sub),
            Fraction(2 * j + (sy + 1) - sub, sub),
        )
        T = _evaluate_tangent(A, vertex)
        proof = certify_interval_pd(_matrix_difference(T, K0, scale_a=1, scale_b=alpha))
        if not proof["positive_definite"]:
            return False, pivots
        pivots.append(proof["minimum_bareiss_pivot"])
    return True, pivots


def verify_adaptive_atlas():
    result = {}
    nx = 4
    halfwidths = (Fraction(3, 2), Fraction(3, 10))
    alpha = Fraction(1, 200)
    base_sub = 8
    for family in FAMILIES:
        free = list(range(2 * (NY + 1), 2 * (nx + 1) * (NY + 1)))
        coefficients = _coefficient_data(nx, family, halfwidths)
        blocks = _precompute_gram_blocks(coefficients)
        K0 = _assemble_K(interval_fdata(nx, family, halfwidths, (0, 0)), free)
        k0_proof = certify_interval_pd(K0)
        if not k0_proof["positive_definite"]:
            raise AssertionError(f"atlas K0 failed: {family}")

        passed = []
        failed = []
        matrix_tests = 0
        pivots = []
        for i in range(base_sub):
            for j in range(base_sub):
                ok, cell_pivots = _check_atlas_cell(
                    blocks, K0, free, i, j, base_sub, alpha
                )
                matrix_tests += 4 if ok else len(cell_pivots) + 1
                if ok:
                    passed.append((i, j, base_sub, 0))
                    pivots.extend(cell_pivots)
                else:
                    failed.append((i, j))

        child_passed = 0
        for i, j in failed:
            for di in (0, 1):
                for dj in (0, 1):
                    ci, cj = 2 * i + di, 2 * j + dj
                    ok, cell_pivots = _check_atlas_cell(
                        blocks, K0, free, ci, cj, 2 * base_sub, alpha
                    )
                    matrix_tests += 4 if ok else len(cell_pivots) + 1
                    if not ok:
                        raise AssertionError(
                            f"atlas child failed: {family}, {(ci, cj)}"
                        )
                    child_passed += 1
                    passed.append((ci, cj, 2 * base_sub, 1))
                    pivots.extend(cell_pivots)

        result[family] = {
            "base_grid": "8x8",
            "alpha": str(alpha),
            "base_pass_cells": len(passed) - child_passed,
            "base_failed_cells": len(failed),
            "child_pass_cells": child_passed,
            "child_failed_cells": 0,
            "final_certified_cells": len(passed),
            "matrix_tests": matrix_tests,
            "minimum_positive_bareiss_pivot": str(min(pivots)),
            "K0_minimum_bareiss_pivot": str(k0_proof["minimum_bareiss_pivot"]),
            "failed_base_cells": [list(cell) for cell in failed],
        }
    return result


def verify_all():
    IV.dps = 50
    return {
        "model": {
            "element": "Q4",
            "quadrature": "2x2 Gauss-Legendre",
            "mesh_ny": 2,
            "length": "4",
            "height": "1",
            "material_D": [[str(x) for x in row] for row in D_RAT],
            "boundary": "left edge clamped",
            "anchor": [0, 0],
        },
        "geometry_determinant_lower_bounds": verify_determinants(),
        "full_box_global_anchor_negative_witnesses": verify_negative_witnesses(),
        "full_box_upper_bounds": verify_full_box_upper(),
        "small_box_two_sided_bounds": verify_small_box(),
        "full_box_adaptive_local_tangent_atlas": verify_adaptive_atlas(),
        "proof_method": {
            "interval": "mpmath.iv, 50 decimal digits, exact rational parameter inputs",
            "matrix_rationalization": "12-decimal rational grid with exact endpoint-distance accounting",
            "operator_error": "n times the maximum entry error, bounded by the Frobenius norm",
            "positive_definiteness": "exact integer Bareiss elimination; every no-pivot leading pivot is positive",
            "scope": "discrete Q4 matrices only",
        },
        "limitations": [
            "No mesh-uniform or continuum coercivity theorem.",
            "No nonlinear geometric-stiffness or prestress tangent lift.",
            "No Kantorovich solution-ball or output-error certificate.",
            "No computational reuse-rate or avoided-factorization measurement.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json",
        type=Path,
        default=Path("experiments/ffd_sos_certificate/results/anchor_tangent_certificates.json"),
    )
    args = parser.parse_args()
    result = verify_all()
    payload = json.dumps(result, indent=2)
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    print(f"Wrote {args.json}")


if __name__ == "__main__":
    main()
