"""Exact (2,1) determinant-image / Bernstein / quadratic-module checks.

All polynomial, Bernstein, moment, and LDL arithmetic is over Fraction.
No SDP solver is used by this module.
"""
from __future__ import annotations

from fractions import Fraction as F
from math import comb
from typing import Sequence

Exp = tuple[int, int]
Poly = dict[Exp, F]
Matrix = Sequence[Sequence[F]]

P_BASIS: tuple[Exp, ...] = tuple((i, j) for i in range(3) for j in range(2))
S1_BASIS: tuple[Exp, ...] = tuple((i, j) for i in range(2) for j in range(2))
S2_BASIS: tuple[Exp, ...] = tuple((i, 0) for i in range(3))
MOMENT_EXPONENTS: tuple[Exp, ...] = tuple(
    (i, j) for i in range(5) for j in range(3)
)
BERNSTEIN_EXPONENTS: tuple[Exp, ...] = tuple(
    (i, j) for i in range(4) for j in range(2)
)


def clean(p: Poly) -> Poly:
    return {e: F(c) for e, c in p.items() if c}


def add(*ps: Poly) -> Poly:
    out: Poly = {}
    for p in ps:
        for e, c in p.items():
            out[e] = out.get(e, F(0)) + F(c)
    return clean(out)


def scale(p: Poly, a: F) -> Poly:
    return clean({e: F(a) * F(c) for e, c in p.items()})


def mul(a: Poly, b: Poly) -> Poly:
    out: Poly = {}
    for (i, j), x in a.items():
        for (k, ell), y in b.items():
            e = (i + k, j + ell)
            out[e] = out.get(e, F(0)) + F(x) * F(y)
    return clean(out)


def deriv(p: Poly, axis: int) -> Poly:
    if axis not in (0, 1):
        raise ValueError("axis must be 0 or 1")
    out: Poly = {}
    for (i, j), c in p.items():
        power = (i, j)[axis]
        if power:
            e = (i - 1, j) if axis == 0 else (i, j - 1)
            out[e] = F(c) * power
    return clean(out)


def determinant(p: Poly, q: Poly) -> Poly:
    return add(mul(deriv(p, 0), deriv(q, 1)),
               scale(mul(deriv(p, 1), deriv(q, 0)), F(-1)))


def bernstein_31(f: Poly) -> tuple[F, ...]:
    if any(i > 3 or j > 1 for i, j in f):
        raise ValueError("determinant exceeds bidegree (3,1)")
    out = []
    for i in range(4):
        for j in range(2):
            value = F(0)
            for (a, b), c in f.items():
                if a <= i and b <= j:
                    value += F(c) * F(comb(i, a), comb(3, a)) * F(comb(j, b), comb(1, b))
            out.append(value)
    return tuple(out)


def _moment(L: Sequence[F], i: int, j: int) -> F:
    if len(L) != 15 or not (0 <= i <= 4 and 0 <= j <= 2):
        raise ValueError("functional must have 15 moments indexed by 0<=i<=4, 0<=j<=2")
    return F(L[i * 3 + j])


def moment_matrices(L: Sequence[F]) -> tuple[list[list[F]], list[list[F]], list[list[F]]]:
    if len(L) != 15:
        raise ValueError("functional must have 15 coordinates")

    def build(basis: Sequence[Exp], kind: str) -> list[list[F]]:
        result = []
        for i, j in basis:
            row = []
            for k, ell in basis:
                a, b = i + k, j + ell
                if kind == "s0":
                    value = _moment(L, a, b)
                elif kind == "x":
                    value = _moment(L, a + 1, b) - _moment(L, a + 2, b)
                else:
                    value = _moment(L, a, b + 1) - _moment(L, a, b + 2)
                row.append(value)
            result.append(row)
        return result

    return build(P_BASIS, "s0"), build(S1_BASIS, "x"), build(S2_BASIS, "y")


def exact_psd_ldlt(matrix: Matrix) -> dict[str, object]:
    a = [[F(x) for x in row] for row in matrix]
    n = len(a)
    if n == 0 or any(len(row) != n for row in a):
        raise ValueError("matrix must be nonempty and square")
    if any(a[i][j] != a[j][i] for i in range(n) for j in range(n)):
        raise ValueError("matrix must be symmetric")
    pivots: list[F] = []
    perm = list(range(n))
    for k in range(n):
        if a[k][k] < 0:
            return {"is_psd": False, "pivots": tuple(pivots), "failure": a[k][k]}
        pivot_index = next((r for r in range(k, n) if a[r][r] > 0), None)
        if pivot_index is None:
            if any(a[r][s] for r in range(k, n) for s in range(k, n)):
                return {"is_psd": False, "pivots": tuple(pivots), "failure": "zero_diagonal_nonzero_block"}
            return {"is_psd": True, "pivots": tuple(pivots), "permutation": tuple(perm)}
        if pivot_index != k:
            a[k], a[pivot_index] = a[pivot_index], a[k]
            for row in a:
                row[k], row[pivot_index] = row[pivot_index], row[k]
            perm[k], perm[pivot_index] = perm[pivot_index], perm[k]
        pivot = a[k][k]
        pivots.append(pivot)
        for i in range(k + 1, n):
            for j in range(i, n):
                v = a[j][i] - a[i][k] * a[j][k] / pivot
                a[j][i] = a[i][j] = v
        for i in range(k + 1, n):
            a[i][k] = a[k][i] = F(0)
    return {"is_psd": True, "pivots": tuple(pivots), "permutation": tuple(perm)}


def verify_dual(f: Poly, L: Sequence[F]) -> dict[str, object]:
    if len(L) != 15:
        raise ValueError("functional must have 15 coordinates")
    pairing = sum((F(L[i * 3 + j]) * F(f.get((i, j), 0))
                   for i in range(5) for j in range(3)), F(0))
    moments = moment_matrices(L)
    checks = tuple(exact_psd_ldlt(m) for m in moments)
    return {
        "verified": pairing == -1 and all(c["is_psd"] for c in checks),
        "pairing": pairing,
        "moment_psd": tuple(c["is_psd"] for c in checks),
        "moment_pivots": tuple(c["pivots"] for c in checks),
        "moment_matrices": tuple(tuple(tuple(row) for row in m) for m in moments),
    }


# Simpler exact (2,1) counterexample: det D(y*A, y*B) = 4*x*y*(1-x).
COUNTEREXAMPLE_P: Poly = {
    (0, 1): F(-1, 2), (1, 1): F(1), (2, 1): F(1),
}
COUNTEREXAMPLE_Q: Poly = {
    (0, 1): F(3, 2), (1, 1): F(-3), (2, 1): F(1),
}
COUNTEREXAMPLE_F: Poly = {
    (1, 1): F(4), (2, 1): F(-4),
}

# An exact determinant-image sample found by a small-coefficient search.
SAMPLE_P: Poly = {
    (2, 1): F(-2), (2, 0): F(2), (1, 1): F(2),
    (1, 0): F(-1), (0, 1): F(2), (0, 0): F(-2),
}
SAMPLE_Q: Poly = {
    (2, 1): F(2), (2, 0): F(-2), (1, 1): F(1),
    (1, 0): F(-2), (0, 1): F(-2),
}


def qm_polynomial(q0: Matrix, q1: Matrix, q2: Matrix) -> Poly:
    def gram(q: Matrix, basis: Sequence[Exp]) -> Poly:
        if len(q) != len(basis) or any(len(row) != len(basis) for row in q):
            raise ValueError("Gram shape does not match basis")
        out: Poly = {}
        for r, e in enumerate(basis):
            for s, h in enumerate(basis):
                target = (e[0] + h[0], e[1] + h[1])
                out[target] = out.get(target, F(0)) + F(q[r][s])
        return clean(out)

    return add(
        gram(q0, P_BASIS),
        mul({(1, 0): F(1), (2, 0): F(-1)}, gram(q1, S1_BASIS)),
        mul({(0, 1): F(1), (0, 2): F(-1)}, gram(q2, S2_BASIS)),
    )


def verify_primal(f: Poly, q0: Matrix, q1: Matrix, q2: Matrix) -> dict[str, object]:
    checks = tuple(exact_psd_ldlt(q) for q in (q0, q1, q2))
    represented = qm_polynomial(q0, q1, q2)
    residual = tuple(
        represented.get(e, F(0)) - F(f.get(e, 0))
        for e in MOMENT_EXPONENTS
    )
    return {
        "verified": all(c["is_psd"] for c in checks) and all(v == 0 for v in residual),
        "gram_psd": tuple(c["is_psd"] for c in checks),
        "gram_pivots": tuple(c["pivots"] for c in checks),
        "residual": residual,
    }


def sample_primal_certificate() -> tuple[list[list[F]], list[list[F]], list[list[F]]]:
    """Exact SOS decomposition for SAMPLE_P/Q.

    f = 6(1+x^2)(1-y)^2 + 3x^2
        + 3x(1-x) + 6y(1-y)(1+x^2).
    """
    q0 = [[F(0) for _ in P_BASIS] for _ in P_BASIS]
    # 6*(1-y)^2 and 6*x^2*(1-y)^2 as rank-one Gram blocks.
    q0[0][0] = F(6)
    q0[0][1] = q0[1][0] = F(-6)
    q0[1][1] = F(6)
    q0[2][2] = F(9)
    q0[2][3] = q0[3][2] = F(-6)
    q0[3][3] = F(6)
    q1 = [[F(0) for _ in S1_BASIS] for _ in S1_BASIS]
    q1[0][0] = F(3)
    q2 = [[F(0) for _ in S2_BASIS] for _ in S2_BASIS]
    q2[0][0] = F(6)
    q2[1][1] = F(6)
    return q0, q1, q2
