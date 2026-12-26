"""Certified quadrature-level geometry bounds and reproducible discrete Korn audit.

Run from repository root:
  python experiments/ffd_sos_certificate/audit_pullback_certified.py \
      --box 0.1 0.3 --meshes 8x2 16x4

This script separates two kinds of output:
  * Geometry bounds: outward-rounded mpmath interval enclosures.  The
    parameter-box supremum is reduced to its four corners by convexity of
    ||v(z)||/r(z), where v and r are affine in z and r is positive.
    These bounds cover the Q4 Gauss points used by the implementation.
  * Korn constants: the exact finite-element quotient is evaluated through
    a floating-point generalized eigenproblem.  It is reproducible but is
    NOT an interval-certified lower bound for the smallest eigenvalue.
    Therefore the resulting C_K is a numerical estimate, not a rigorous
    theorem constant.

For a rigorous theorem, certify a lower bound for the generalized
eigenvalue (or a safe upper bound for C_K) using an exact/interval PSD
verification.  Do not label the floating-point eigenvalue as a proof.
"""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

import mpmath as mp
import numpy as np
from scipy.linalg import eigvalsh

from family_b import C, H, L, PropF


def iv_fraction(value):
    """Create an outward-rounded interval from a decimal or rational input."""
    f = value if isinstance(value, Fraction) else Fraction(str(value))
    return mp.iv.mpf(f.numerator) / f.denominator


def interval_upper(x):
    # One-ULP outward rounding after conversion to binary float.
    return float(np.nextafter(float(x.b), np.inf))


def interval_lower(x):
    # One-ULP outward rounding after conversion to binary float.
    return float(np.nextafter(float(x.a), -np.inf))


def parameter_corners():
    return ((-1, -1), (-1, 1), (1, -1), (1, 1))


def certified_geometry_bounds(nx, ny, box, dps=50):
    """Bound eta and det(A) at every Q4 Gauss point, over the full box.

    For Family B camber+thick, relative to z=0:
      r = 1 + mu1*(1-2t)
      s = beta/(H/(2*ny))
      eta = sqrt(s^2 + (1-r)^2)/r
      det(A) = r.

    For fixed quadrature point, (s,1-r) and r are affine in z.
    If r>0 on the box, (s,1-r)/r at an interior point is a convex
    combination of its values at the box vertices, with weights
    proportional to the positive vertex values of r.  Its Euclidean norm
    is therefore bounded by the maximum at the four parameter corners.
    """
    if ny != 2:
        # The same formula works for general ny; retain explicit support.
        pass
    old_dps = mp.iv.dps
    mp.iv.dps = dps
    try:
        b0, b1 = map(iv_fraction, box)
        HH = iv_fraction(H)
        LL = iv_fraction(L)
        nx_i, ny_i = iv_fraction(nx), iv_fraction(ny)
        xi_g = 1 / mp.iv.sqrt(3)
        eta_g = 1 / mp.iv.sqrt(3)
        eta_upper = 0.0
        eta_witness = None
        j_lower = float("inf")
        j_upper = 0.0
        for i in range(nx):
            t0 = iv_fraction(i) / nx_i
            t1 = iv_fraction(i + 1) / nx_i
            delta_sin = mp.iv.sin(mp.iv.pi * t1) - mp.iv.sin(mp.iv.pi * t0)
            for j in range(ny):
                for xi in (-xi_g, xi_g):
                    t = (t0 + t1) / 2 + xi / (2 * nx_i)
                    for et in (-eta_g, eta_g):
                        e = iv_fraction(j) / ny_i - iv_fraction("0.5") + et / (2 * ny_i)
                        for z0, z1 in parameter_corners():
                            mu0 = b0 * z0
                            mu1 = b1 * z1
                            r = 1 + mu1 * (1 - 2 * t)
                            if interval_lower(r) <= 0:
                                raise ArithmeticError(
                                    f"det(A) not certified positive at element {(i,j)}"
                                )
                            beta = -HH * mu1 * e / nx_i + mu0 * delta_sin / 2
                            s = beta / (HH / (2 * ny_i))
                            eta_value = mp.iv.sqrt(s*s + (1-r)*(1-r)) / r
                            ub = interval_upper(eta_value)
                            if ub > eta_upper:
                                eta_upper = ub
                                eta_witness = {
                                    "element": [i, j],
                                    "natural_point": [str(xi), str(et)],
                                    "parameter_corner": [z0, z1],
                                }
                            j_lower = min(j_lower, interval_lower(r))
                            j_upper = max(j_upper, interval_upper(r))
        return {
            "eta_upper_certified_at_gauss_points": eta_upper,
            "j_minus_lower_certified_at_gauss_points": j_lower,
            "j_plus_upper_certified_at_gauss_points": j_upper,
            "eta_max_enclosure_location": eta_witness,
            "interval_decimal_precision": dps,
            "parameter_corner_reduction": "proved by affine-over-positive-affine convexity",
        }
    finally:
        mp.iv.dps = old_dps


def assemble_discrete_korn_matrices(nx, ny):
    """Assemble K_sym and K_grad on the clamped Q4 reference mesh.

    K_sym represents integral (eps11^2 + eps22^2 + 2 eps12^2).
    Engineering shear gamma=2 eps12 is therefore weighted by 1/2.
    K_grad represents integral |grad u|_F^2.
    """
    C.NY = ny
    model = PropF(nx, (0.0, 0.0), "camber+thick")
    ndof = model.NDOF
    Ksym = np.zeros((ndof, ndof), dtype=float)
    Kgrad = np.zeros((ndof, ndof), dtype=float)
    gauss = 1.0 / np.sqrt(3.0)
    X = np.zeros((ndof // 2, 2), dtype=float)
    for i in range(nx + 1):
        for j in range(ny + 1):
            X[model.nid(i, j)] = (L * i / nx, H * (j / ny - 0.5))
    for i in range(nx):
        for j in range(ny):
            nodes = (model.nid(i, j), model.nid(i + 1, j),
                     model.nid(i + 1, j + 1), model.nid(i, j + 1))
            dofs = [d for node in nodes for d in (2*node, 2*node+1)]
            for xi in (-gauss, gauss):
                for et in (-gauss, gauss):
                    dN = 0.25 * np.array([
                        [-(1-et), 1-et, 1+et, -(1+et)],
                        [-(1-xi), -(1+xi), 1+xi, 1-xi],
                    ])
                    J = dN @ X[list(nodes)]
                    det = float(np.linalg.det(J))
                    G = np.linalg.solve(J, dN)
                    B = np.zeros((3, 8))
                    B[0, 0::2] = G[0]
                    B[1, 1::2] = G[1]
                    B[2, 0::2] = G[1]
                    B[2, 1::2] = G[0]
                    W = np.diag((1.0, 1.0, 0.5))
                    Ksym[np.ix_(dofs, dofs)] += B.T @ W @ B * det

                    Grad = np.zeros((4, 8))
                    Grad[0, 0::2] = G[0]  # du/dx
                    Grad[1, 0::2] = G[1]  # du/dy
                    Grad[2, 1::2] = G[0]  # dv/dx
                    Grad[3, 1::2] = G[1]  # dv/dy
                    Kgrad[np.ix_(dofs, dofs)] += Grad.T @ Grad * det

    free = np.arange(2*(ny+1), ndof)
    return Ksym[np.ix_(free, free)], Kgrad[np.ix_(free, free)]


def discrete_korn_estimate(nx, ny):
    Ksym, Kgrad = assemble_discrete_korn_matrices(nx, ny)
    vals = eigvalsh(0.5*(Ksym+Ksym.T), 0.5*(Kgrad+Kgrad.T))
    lam_min = float(vals[0])
    if not np.isfinite(lam_min) or lam_min <= 0:
        raise ArithmeticError(f"non-positive discrete Korn eigenvalue: {lam_min}")
    return {
        "discrete_lambda_min_numeric": lam_min,
        "discrete_C_K_numeric": float(1.0 / np.sqrt(lam_min)),
        "eigenvalue_count": int(len(vals)),
        "certification_status": "FLOATING_POINT_ESTIMATE_ONLY",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meshes", nargs="+", default=("8x2", "16x4"))
    parser.add_argument("--box", nargs=2, type=float, default=(1.5, 0.3))
    parser.add_argument("--dps", type=int, default=50)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args()
    if args.dps < 20:
        parser.error("--dps must be at least 20")
    if len(args.box) != 2 or any(not np.isfinite(v) or v < 0 for v in args.box):
        parser.error("--box requires two finite nonnegative half-widths")

    rows = []
    for mesh in args.meshes:
        nx, ny = (int(v) for v in mesh.lower().split("x"))
        geom = certified_geometry_bounds(nx, ny, args.box, args.dps)
        korn = discrete_korn_estimate(nx, ny)
        row = {"mesh": mesh.lower(), "box_halfwidths": list(args.box),
               **geom, **korn}
        rows.append(row)
        print(f"{mesh}: eta <= {geom['eta_upper_certified_at_gauss_points']:.12g}; "
              f"j- >= {geom['j_minus_lower_certified_at_gauss_points']:.12g}; "
              f"j+ <= {geom['j_plus_upper_certified_at_gauss_points']:.12g}; "
              f"C_K(discrete, numeric)={korn['discrete_C_K_numeric']:.12g}; "
              f"status={korn['certification_status']}")

    print("\nGeometry bounds are interval-enclosed over the parameter box at all "
          "implemented Q4 Gauss points.")
    print("Korn constants are floating-point generalized-eigenvalue estimates, "
          "not certified upper bounds.")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {args.json}")


if __name__ == "__main__":
    main()
