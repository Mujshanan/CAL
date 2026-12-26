"""Exact-rational certificates and three-state decisions for bounded code reuse.

The matrix-entry interval is assumed to enclose the *assembled* symmetric
operator perturbation uniformly over a declared parameter cell. The Frobenius
majorant below turns that enclosure into a rigorous relative operator bound.
It is deliberately conservative and does not pretend to build Family B's
element interval assembly; that upstream enclosure remains a separate task.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import isqrt


def _q(value):
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        return Fraction(value)
    if isinstance(value, float):
        return Fraction(str(value))
    return Fraction(value)


def _matrix(value, name):
    rows = [list(map(_q, row)) for row in value]
    n = len(rows)
    if n == 0 or any(len(row) != n for row in rows):
        raise ValueError(f"{name} must be a nonempty square matrix")
    for i in range(n):
        for j in range(i):
            if rows[i][j] != rows[j][i]:
                raise ValueError(f"{name} must be symmetric")
    return rows


def _vector(value, n, name):
    out = list(map(_q, value))
    if len(out) != n:
        raise ValueError(f"{name} must have length {n}")
    return out


def _inverse(A):
    n = len(A)
    work = [A[i][:] + [Fraction(int(i == j)) for j in range(n)]
            for i in range(n)]
    for col in range(n):
        pivot = next((r for r in range(col, n) if work[r][col]), None)
        if pivot is None:
            raise ValueError("reference stiffness is singular")
        work[col], work[pivot] = work[pivot], work[col]
        scale = work[col][col]
        work[col] = [x / scale for x in work[col]]
        for row in range(n):
            if row == col:
                continue
            factor = work[row][col]
            if factor:
                work[row] = [x - factor*y
                             for x, y in zip(work[row], work[col])]
    return [row[n:] for row in work]


def _is_spd(A):
    """Exact no-pivot LDL test; valid for symmetric positive definiteness."""
    n = len(A)
    work = [row[:] for row in A]
    for k in range(n):
        pivot = work[k][k]
        if pivot <= 0:
            return False
        for i in range(k + 1, n):
            for j in range(i, n):
                value = work[j][i] - work[i][k] * work[j][k] / pivot
                work[j][i] = value
                work[i][j] = value
    return True


def _is_psd(A):
    """Exact rational PSD test by positive-pivot Schur complements."""
    work = [row[:] for row in A]
    while work:
        n = len(work)
        if any(work[i][i] < 0 for i in range(n)):
            return False
        pivot_index = next((i for i in range(n) if work[i][i] > 0), None)
        if pivot_index is None:
            return all(work[i][j] == 0 for i in range(n) for j in range(n))
        order = [pivot_index] + [i for i in range(n) if i != pivot_index]
        work = [[work[i][j] for j in order] for i in order]
        pivot = work[0][0]
        work = [[work[i][j] - work[i][0]*work[0][j]/pivot
                 for j in range(1, n)] for i in range(1, n)]
    return True


def _quad(x, A, y=None):
    y = x if y is None else y
    return sum(x[i] * A[i][j] * y[j]
               for i in range(len(x)) for j in range(len(y)))


def _matvec(A, x):
    return [sum(a*b for a, b in zip(row, x)) for row in A]


def _ceil_sqrt(value, scale=10**12):
    """Rational upper enclosure of sqrt(value), with denominator scale."""
    value = _q(value)
    if value < 0:
        raise ValueError("square-root argument must be nonnegative")
    if value == 0:
        return Fraction(0)
    n = value.numerator * scale * scale
    d = value.denominator
    k = isqrt(n // d)
    if k*k*d < n:
        k += 1
    return Fraction(k, scale)


@dataclass(frozen=True)
class CellCertificate:
    eta: Fraction
    reference_compliance: Fraction
    compliance_lower: Fraction
    compliance_upper: Fraction
    reference_displacement: Fraction
    displacement_radius: Fraction
    displacement_lower: Fraction
    displacement_upper: Fraction
    box: tuple
    status: str
    proof: dict


def certify_cell_from_global_interval(K0, load, delta_lower, delta_upper,
                                      displacement_vector, box,
                                      eta_scale=10**12):
    """Certify one cell from exact rational bounds on assembled Delta K.

    Each entry [delta_lower[i][j], delta_upper[i][j]] must contain the
    corresponding entry of K(z)-K0 for every z in the declared cell.
    Symmetry of the interval data is required. The returned eta uses
    ||K0^-1||_F ||Delta K||_F as a uniform spectral-norm majorant.
    """
    K0 = _matrix(K0, "K0")
    n = len(K0)
    if not _is_spd(K0):
        raise ValueError("reference stiffness K0 must be positive definite")
    lo = _matrix(delta_lower, "delta_lower")
    hi = _matrix(delta_upper, "delta_upper")
    if len(lo) != n or len(hi) != n:
        raise ValueError("perturbation interval dimensions must match K0")
    if any(lo[i][j] > hi[i][j] for i in range(n) for j in range(n)):
        raise ValueError("each perturbation lower bound must not exceed its upper bound")
    P = _vector(load, n, "load")
    e = _vector(displacement_vector, n, "displacement_vector")
    normalized_box = tuple((_q(a), _q(b)) for a, b in box)
    if not normalized_box or any(a >= b for a, b in normalized_box):
        raise ValueError("cell box must contain positive-width intervals")

    inv0 = _inverse(K0)
    inv_frobenius_sq = sum(x*x for row in inv0 for x in row)
    delta_frobenius_sq = sum(
        max(abs(lo[i][j]), abs(hi[i][j]))**2
        for i in range(n) for j in range(n)
    )
    if type(eta_scale) is not int or eta_scale < 1:
        raise ValueError("eta_scale must be a positive integer")
    eta = _ceil_sqrt(inv_frobenius_sq * delta_frobenius_sq, eta_scale)
    proof_inputs = {
        "reference_stiffness": [[str(x) for x in row] for row in K0],
        "load": [str(x) for x in P],
        "displacement_vector": [str(x) for x in e],
        "delta_lower": [[str(x) for x in row] for row in lo],
        "delta_upper": [[str(x) for x in row] for row in hi],
        "cell_box": [[str(a), str(b)] for a, b in normalized_box],
    }

    C0 = _quad(P, inv0)
    if C0 <= 0:
        raise ValueError("reference compliance must be strictly positive")
    q0 = _quad(e, inv0, P)
    dual_energy = _quad(e, inv0)
    if dual_energy < 0:
        raise AssertionError("SPD reference produced negative dual energy")

    if eta >= 1:
        return CellCertificate(
            eta, C0, Fraction(0), Fraction(0), q0, Fraction(0),
            q0, q0, normalized_box, "ABSTAIN_ETA_NOT_BELOW_ONE",
            proof_inputs | {
                "eta_method": "inverse-Frobenius times perturbation-Frobenius",
                "eta_squared_majorant": inv_frobenius_sq*delta_frobenius_sq,
                "inverse_frobenius_squared": inv_frobenius_sq,
                "perturbation_frobenius_squared": delta_frobenius_sq,
            },
        )

    compliance_lower = C0 / (1 + eta)
    compliance_upper = C0 / (1 - eta)
    radius_factor = eta / (1 - eta)
    radius = radius_factor * _ceil_sqrt(dual_energy*C0, eta_scale)
    return CellCertificate(
        eta, C0, compliance_lower, compliance_upper, q0, radius,
        q0-radius, q0+radius, normalized_box, "CERTIFIED",
        proof_inputs | {
            "eta_method": "inverse-Frobenius times perturbation-Frobenius",
            "eta_squared_majorant": inv_frobenius_sq*delta_frobenius_sq,
            "inverse_frobenius_squared": inv_frobenius_sq,
            "perturbation_frobenius_squared": delta_frobenius_sq,
            "operator_inequality": "-eta*K0 <= DeltaK(z) <= eta*K0",
            "uniformity_source": "caller-supplied assembled entrywise interval enclosure",
            "load_perturbation_rho": Fraction(0),
            "displacement_bound": (
                "eta/(1-eta) * sqrt((e^T K0^-1 e) * C0)"
            ),
            "sqrt_rounding": "outward rational upper bound",
        },
    )


def _constraint_state(lower, upper, limit, absolute=False):
    limit = _q(limit)
    if limit < 0:
        raise ValueError("constraint limit must be nonnegative")
    if absolute:
        worst = max(abs(lower), abs(upper))
        if worst <= limit:
            return "CERTIFIED_PASS"
        if lower > limit or upper < -limit:
            return "CERTIFIED_FAIL"
        return "UNDECIDED"
    if upper <= limit:
        return "CERTIFIED_PASS"
    if lower > limit:
        return "CERTIFIED_FAIL"
    return "UNDECIDED"


def decide_query(certificate, z, compliance_limit, displacement_limit):
    """Return combined three-state result; refuse outside/abstaining queries."""
    point = tuple(_q(x) for x in z)
    if len(point) != len(certificate.box) or any(
        not lo <= x <= hi for x, (lo, hi) in zip(point, certificate.box)
    ):
        return {"state": "REFUSED", "reason": "OUT_OF_REGISTERED_CELL"}
    if certificate.status != "CERTIFIED":
        return {"state": "ABSTAIN", "reason": certificate.status}
    c_state = _constraint_state(
        certificate.compliance_lower, certificate.compliance_upper,
        compliance_limit,
    )
    d_state = _constraint_state(
        certificate.displacement_lower, certificate.displacement_upper,
        displacement_limit, absolute=True,
    )
    if "CERTIFIED_FAIL" in (c_state, d_state):
        overall = "CERTIFIED_FAIL"
    elif c_state == d_state == "CERTIFIED_PASS":
        overall = "CERTIFIED_PASS"
    else:
        overall = "UNDECIDED"
    return {
        "state": overall,
        "compliance_state": c_state,
        "displacement_state": d_state,
        "fallback_required": overall == "UNDECIDED",
        "reason": "INTERVAL_STRADDLES_LIMIT" if overall == "UNDECIDED" else None,
    }
