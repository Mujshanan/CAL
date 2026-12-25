"""Rigorous interval coefficients for the Family B scalar SOS polynomial.

All geometry/material inputs are interpreted as exact decimal rationals.  The
only non-rational primitive is the Gauss coordinate sqrt(1/3), enclosed by
mpmath.iv.  The returned scalar polynomial is the coefficient-wise midpoint;
its exact rational l1 radius pays for every interval coefficient and the
midpoint-to-binary-float conversion used by the SDP/exact-SOS pipeline.
"""
from __future__ import annotations

from fractions import Fraction
import math

import mpmath as mp


def _q(value):
    return Fraction(str(value))


def _ivq(iv, value):
    q = value if isinstance(value, Fraction) else Fraction(value)
    return iv.mpf(q.numerator) / q.denominator


def _endpoint_fraction(endpoint):
    """Convert an mpmath binary endpoint to its exact rational value."""
    sign, man, exponent, _ = endpoint._mpi_[0]
    value = Fraction(man)
    if exponent >= 0:
        value *= 2 ** exponent
    else:
        value /= 2 ** (-exponent)
    return -value if sign else value


def _bounds(x):
    return (_endpoint_fraction(x.a), _endpoint_fraction(x.b))


def _radius_about_float(x):
    lo, hi = _bounds(x)
    midpoint = float((lo + hi) / 2)
    represented = Fraction.from_float(midpoint)
    return midpoint, max(abs(represented - lo), abs(hi - represented))


def _add_matrix(A, B):
    return [[A[i][j] + B[i][j] for j in range(len(A[0]))]
            for i in range(len(A))]


def _sub_matrix(A, B):
    return [[A[i][j] - B[i][j] for j in range(len(A[0]))]
            for i in range(len(A))]


def _transpose(A):
    return [list(row) for row in zip(*A)]


def _matmul(A, B, zero):
    return [[sum((A[i][k] * B[k][j] for k in range(len(B))), zero)
             for j in range(len(B[0]))] for i in range(len(A))]


def _geometry(model, z, t, e, iv):
    L, H = _ivq(iv, _q(4.0)), _ivq(iv, _q(1.0))
    b0, b1 = (_ivq(iv, _q(v)) for v in model.b)
    z0, z1 = (_ivq(iv, Fraction(v)) for v in z)
    mu0, mu1 = b0*z0, b1*z1
    st = iv.sin(iv.pi*t)
    if model.family_name == "camber+thick":
        y = e*H*(1 + mu1*(1-2*t)) + mu0*st
    elif model.family_name == "camber+camber2":
        y = e*H + mu0*st + mu1*iv.sin(2*iv.pi*t)
    elif model.family_name == "camber+thick2":
        y = e*H*(1 + mu1*st) + mu0*st
    else:
        raise ValueError(f"unsupported Family B geometry: {model.family_name}")
    return L*t, y


def _quadrature_factor(model, i, j, xi, eta, z, iv):
    """Return det(J) and F=det(J)B as interval objects (3x8)."""
    zero = iv.mpf(0)
    ny, nx = model.NDOF and model.NDOF // (2*(model.NX+1)) - 1, model.NX
    node_coords = []
    for ii, jj in ((i,j), (i+1,j), (i+1,j+1), (i,j+1)):
        t = _ivq(iv, Fraction(ii, nx))
        e = _ivq(iv, Fraction(jj, ny) - Fraction(1, 2))
        node_coords.append(_geometry(model, z, t, e, iv))
    dN = [
        [-(1-eta)/4, (1-eta)/4, (1+eta)/4, -(1+eta)/4],
        [-(1-xi)/4, -(1+xi)/4, (1+xi)/4, (1-xi)/4],
    ]
    J = [[sum((dN[r][a]*node_coords[a][c] for a in range(4)), zero)
          for c in range(2)] for r in range(2)]
    det = J[0][0]*J[1][1] - J[0][1]*J[1][0]
    adj = [[J[1][1], -J[0][1]], [-J[1][0], J[0][0]]]
    F = _matmul(adj, dN, zero)
    # Engineering-strain arrangement: [xx, yy, xy].
    dB = [[zero for _ in range(8)] for _ in range(3)]
    for a in range(4):
        dB[0][2*a] = F[0][a]
        dB[1][2*a+1] = F[1][a]
        dB[2][2*a] = F[1][a]
        dB[2][2*a+1] = F[0][a]
    return det, dB


def _outer_energy(Fa, D, Fb, zero):
    """Return Fa.T D Fb (8x8), with interval scalar entries."""
    DF = _matmul(D, Fb, zero)
    return _matmul(_transpose(Fa), DF, zero)


def interval_polynomial_g(model, basis, Y, order, dps=70):
    """Enclose every coefficient of g=2 p^T u-u^T K_s u.

    Returns (g_midpoint, coefficient_l1_radius, diagnostics).  The radius is
    a Fraction and includes all interval widths plus rounding each midpoint
    coefficient to the exact IEEE-754 float consumed by the SDP.
    """
    if order < 1:
        raise ValueError("order must be >= 1")
    if len(basis) != len(Y):
        raise ValueError("basis and trial-vector rows disagree")
    iv = mp.iv
    old_dps = iv.dps
    iv.dps = int(dps)
    try:
        zero = iv.mpf(0)
        # Exact plane-stress matrix for E=1, nu=3/10:
        # [[100/91,30/91,0],[30/91,100/91,0],[0,0,35/91]].
        D = [
            [_ivq(iv, Fraction(100,91)), _ivq(iv, Fraction(30,91)), zero],
            [_ivq(iv, Fraction(30,91)), _ivq(iv, Fraction(100,91)), zero],
            [zero, zero, _ivq(iv, Fraction(35,91))],
        ]
        # Exact PSD follows from positive leading principal minors:
        # 100/91 > 0, (10000-900)/91^2 > 0, and 35/91 > 0.
        ny = model.NDOF // (2*(model.NX+1)) - 1
        gauss = 1 / iv.sqrt(3)
        accum = {}
        theta_max = Fraction(0)
        d0_min = None
        quadrature_count = 0

        # Linear term is exact for the integer unit load and binary Y entries.
        for r, (a,b) in enumerate(basis):
            linear = sum((Fraction.from_float(float(model.p[k])) *
                          Fraction.from_float(float(Y[r][k]))
                          for k in range(len(model.p))), Fraction(0))
            key = (a,b)
            accum[key] = zero + _ivq(iv, 2*linear)

        for i in range(model.NX):
            for j in range(ny):
                dofs = [d for node in
                        (i*(ny+1)+j, (i+1)*(ny+1)+j,
                         (i+1)*(ny+1)+j+1, i*(ny+1)+j+1)
                        for d in (2*node, 2*node+1)]
                free_index = {int(dof): index
                              for index, dof in enumerate(model.FREE)}
                localY = [[
                    (Fraction.from_float(float(Y[r][free_index[dof]]))
                     if dof in free_index else Fraction(0))
                    for dof in dofs
                ] for r in range(len(basis))]
                for xi in (-gauss, gauss):
                    for eta in (-gauss, gauss):
                        d0, F0 = _quadrature_factor(
                            model, i, j, xi, eta, (Fraction(0),Fraction(0)), iv
                        )
                        d1, F_at_10 = _quadrature_factor(
                            model, i, j, xi, eta, (Fraction(1),Fraction(0)), iv
                        )
                        d2, F_at_01 = _quadrature_factor(
                            model, i, j, xi, eta, (Fraction(0),Fraction(1)), iv
                        )
                        d0lo, _ = _bounds(d0)
                        if d0lo <= 0:
                            raise ArithmeticError("reference determinant interval is not positive")
                        # The geometry class proves det(J) is independent of z0.
                        # Check the interval evaluations overlap before imposing alpha_0=0.
                        diff0 = d1 - d0
                        dlo, dhi = _bounds(diff0)
                        if dlo > 0 or dhi < 0:
                            raise ArithmeticError("determinant z0-independence check failed")
                        alpha = (d2-d0)/d0
                        alo, ahi = _bounds(alpha)
                        theta_q = max(abs(alo), abs(ahi))
                        if theta_q >= 1:
                            raise ArithmeticError("certified reciprocal theta is >= 1")
                        theta_max = max(theta_max, theta_q)
                        d0_min = d0lo if d0_min is None else min(d0_min, d0lo)

                        F1 = _sub_matrix(F_at_10, F0)
                        F2 = _sub_matrix(F_at_01, F0)
                        N = {
                            (0,0): _outer_energy(F0,D,F0,zero),
                            (1,0): _add_matrix(
                                _outer_energy(F0,D,F1,zero),
                                _outer_energy(F1,D,F0,zero)),
                            (0,1): _add_matrix(
                                _outer_energy(F0,D,F2,zero),
                                _outer_energy(F2,D,F0,zero)),
                            (2,0): _outer_energy(F1,D,F1,zero),
                            (1,1): _add_matrix(
                                _outer_energy(F1,D,F2,zero),
                                _outer_energy(F2,D,F1,zero)),
                            (0,2): _outer_energy(F2,D,F2,zero),
                        }
                        theta_iv = _ivq(iv, theta_q)
                        rho = theta_iv**order/(1-theta_iv)
                        reciprocal = {}
                        power = zero + 1
                        for k in range(order):
                            reciprocal[(0,k)] = power/d0
                            power *= -alpha
                        reciprocal[(0,0)] += rho/d0

                        # Contract each local polynomial matrix with the exact
                        # binary-rational trial vector before global coefficient accumulation.
                        local_K = {}
                        for nm, Nmat in N.items():
                            for rm, rc in reciprocal.items():
                                key = (nm[0]+rm[0], nm[1]+rm[1])
                                if key not in local_K:
                                    local_K[key] = [[zero for _ in range(8)] for _ in range(8)]
                                for aa in range(8):
                                    for bb in range(8):
                                        local_K[key][aa][bb] += Nmat[aa][bb]*rc

                        for key, Km in local_K.items():
                            for r in range(len(basis)):
                                for s in range(len(basis)):
                                    value = zero
                                    for aa in range(8):
                                        if localY[r][aa] == 0:
                                            continue
                                        for bb in range(8):
                                            if localY[s][bb] != 0:
                                                value += (_ivq(iv, localY[r][aa]) *
                                                          Km[aa][bb] *
                                                          _ivq(iv, localY[s][bb]))
                                    gkey = (basis[r][0]+basis[s][0]+key[0],
                                            basis[r][1]+basis[s][1]+key[1])
                                    accum[gkey] = accum.get(gkey, zero) - value
                        quadrature_count += 1

        g_float = {}
        radius = Fraction(0)
        for key, value in accum.items():
            midpoint, rad = _radius_about_float(value)
            g_float[key] = midpoint
            radius += rad
        return g_float, radius, {
            "theta_upper": theta_max,
            "d0_lower": d0_min,
            "quadrature_points": quadrature_count,
            "coefficient_count": len(accum),
            "coefficient_error_l1": radius,
            "interval_dps": int(dps),
            "material_model": "exact E=1, nu=3/10 plane stress",
        }
    finally:
        iv.dps = old_dps
