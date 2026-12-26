"""Exact-rational bounded reuse witness for a 2x2 SPD compliance problem.

This is a proof-of-concept verifier, not a Family B certificate.  It checks
Loewner and load perturbation inequalities using Fraction arithmetic, then
compares the exact perturbed compliance with the resulting reuse interval.
"""
from fractions import Fraction as Q


def _sym2(A):
    if len(A) != 2 or any(len(row) != 2 for row in A):
        raise ValueError("expected a 2x2 matrix")
    if A[0][1] != A[1][0]:
        raise ValueError("matrix must be symmetric")
    return A


def _add(A, B):
    return [[A[i][j] + B[i][j] for j in range(2)] for i in range(2)]


def _sub(A, B):
    return [[A[i][j] - B[i][j] for j in range(2)] for i in range(2)]


def _scale(a, A):
    return [[a * A[i][j] for j in range(2)] for i in range(2)]


def _det(A):
    return A[0][0] * A[1][1] - A[0][1] * A[1][0]


def _psd2(A):
    """Exact PSD test for a symmetric 2x2 matrix via principal minors."""
    _sym2(A)
    return A[0][0] >= 0 and A[1][1] >= 0 and _det(A) >= 0


def _inv2(A):
    _sym2(A)
    det = _det(A)
    if det <= 0 or A[0][0] <= 0:
        raise ValueError("matrix is not positive definite")
    return [[A[1][1] / det, -A[0][1] / det],
            [-A[1][0] / det, A[0][0] / det]]


def _quad(v, A):
    return sum(v[i] * A[i][j] * v[j]
               for i in range(2) for j in range(2))


def _matvec(A, v):
    return [sum(A[i][j] * v[j] for j in range(2)) for i in range(2)]


def _compliance(K, f):
    return _quad(f, _inv2(K))


def certify_reuse_2x2(K0, f0, dK, df, eta, rho):
    """Verify exact rational witnesses and return a compliance reuse interval.

    eta certifies -eta*K0 <= dK <= eta*K0.
    rho certifies df' inv(K0) df <= rho**2 * C0.
    """
    K0, dK = _sym2(K0), _sym2(dK)
    if eta < 0 or rho < 0 or eta >= 1 or rho >= 1:
        raise ValueError("eta and rho must lie in [0, 1)")
    inv0 = _inv2(K0)
    C0 = _compliance(K0, f0)
    if C0 <= 0:
        raise ValueError("reference compliance must be positive")

    etaK0 = _scale(eta, K0)
    lower_witness = _add(etaK0, dK)   # eta*K0 + dK >= 0
    upper_witness = _sub(etaK0, dK)   # eta*K0 - dK >= 0
    if not _psd2(lower_witness) or not _psd2(upper_witness):
        raise ValueError("operator perturbation Loewner witness failed")

    load_energy = _quad(df, inv0)
    if load_energy > rho * rho * C0:
        raise ValueError("load perturbation witness failed")

    K = _add(K0, dK)
    f = [f0[i] + df[i] for i in range(2)]
    exact = _compliance(K, f)
    lower = C0 * (1 - rho) ** 2 / (1 + eta)
    upper = C0 * (1 + rho) ** 2 / (1 - eta)
    if not lower <= exact <= upper:
        raise AssertionError("exact compliance escaped certified reuse interval")

    return {
        "status": "EXACT_RATIONAL_WITNESS_PASS",
        "eta": eta, "rho": rho, "reference_compliance": C0,
        "perturbed_compliance_exact": exact,
        "reuse_lower": lower, "reuse_upper": upper,
        "operator_lower_psd": True, "operator_upper_psd": True,
        "load_energy": load_energy, "load_bound_squared": rho * rho * C0,
        "reference_solves_reused": True,
    }


def demo():
    K0 = [[Q(4), Q(1)], [Q(1), Q(3)]]
    f0 = [Q(1), Q(2)]
    dK = [[Q(1, 10), Q(1, 20)], [Q(1, 20), Q(-1, 20)]]
    df = [Q(1, 20), Q(-1, 25)]
    return certify_reuse_2x2(K0, f0, dK, df, Q(1, 10), Q(1, 25))


if __name__ == "__main__":
    result = demo()
    for key, value in result.items():
        print(f"{key}: {value}")
