"""Reproduce the Family B pullback/Korn comparison diagnostics.

Run from the repository root:
  python experiments/ffd_sos_certificate/audit_pullback_bound.py

Example reduced-camber comparison:
  python experiments/ffd_sos_certificate/audit_pullback_bound.py \
      --box 0.1 0.3 --meshes 8x2 16x4 \
      --korn 8x2=11.8 16x4=12.4

The Korn constants are supplied inputs, not estimated by this script.  The
geometry and stiffness quantities below are sampled at the 3x3 parameter
grid {-1,0,1}^2 and Q4 Gauss points.  They are diagnostics, not certified
suprema.  In particular, a sampled true stiffness deviation is not a
proof of a box-wide extremum.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.linalg import eigvalsh

# Import the benchmark implementation so geometry, quadrature, material and
# assembly remain tied to the repository's source of truth.
from family_b import C, D, H, L, PropF


D_EIGENVALUES = np.linalg.eigvalsh(np.asarray(D, dtype=float))
if D_EIGENVALUES[0] <= 0.0:
    raise ValueError("constitutive matrix D must be positive definite")
KAPPA_D = float(D_EIGENVALUES[-1] / D_EIGENVALUES[0])


def parameter_grid():
    """Corners, edge midpoints and centre of [-1,1]^2."""
    return [(float(x), float(y)) for x in (-1.0, 0.0, 1.0)
            for y in (-1.0, 0.0, 1.0)]


def element_jacobians(model, z):
    """Yield (J(z), J(0)) at every Q4 Gauss point, in model ordering."""
    nx, ny = model.NX, C.NY
    mu = model.b * np.asarray(z, dtype=float)
    X = np.zeros((model.NDOF // 2, 2), dtype=float)
    X0 = np.zeros_like(X)
    for i in range(nx + 1):
        t = i / nx
        for j in range(ny + 1):
            e = j / ny - 0.5
            X[model.nid(i, j)] = model.fam(mu, t, e)
            X0[model.nid(i, j)] = model.fam(np.zeros(2), t, e)

    g = 1.0 / np.sqrt(3.0)
    for i, j, xi, eta in model.ELQ:
        nodes = (model.nid(i, j), model.nid(i + 1, j),
                 model.nid(i + 1, j + 1), model.nid(i, j + 1))
        dN = 0.25 * np.array([
            [-(1 - eta), 1 - eta, 1 + eta, -(1 + eta)],
            [-(1 - xi), -(1 + xi), 1 + xi, 1 - xi],
        ])
        yield dN @ X[list(nodes)], dN @ X0[list(nodes)]


def sampled_geometry(model):
    """Sample eta and determinant ratios over parameters and Q4 Gauss points."""
    eta_max = 0.0
    j_min = float("inf")
    j_max = 0.0
    eta_at = None
    j_at = None
    for z in parameter_grid():
        for element_index, (J, J0) in enumerate(element_jacobians(model, z)):
            A = J @ np.linalg.inv(J0)
            detA = float(np.linalg.det(A))
            if detA <= 0.0:
                raise ArithmeticError(
                    f"non-positive relative determinant at z={z}, "
                    f"quadrature-point-index={element_index}: {detA}"
                )
            eta = float(np.linalg.norm(np.linalg.solve(A, np.eye(2)) -
                                       np.eye(2), ord=2))
            if eta > eta_max:
                eta_max, eta_at = eta, (z, element_index)
            if detA < j_min:
                j_min, j_at = detA, (z, element_index)
            j_max = max(j_max, detA)
    return {
        "eta_sampled": eta_max,
        "eta_at": eta_at,
        "j_minus_sampled": j_min,
        "j_plus_sampled": j_max,
        "determinant_at_min": j_at,
    }


def sampled_true_stiffness_deviation(model):
    """Max sampled |lambda(K(z),K(0))-1| on the parameter 3x3 grid."""
    K0 = model.exact_stiffness((0.0, 0.0))
    # Symmetrize only to remove floating-point assembly asymmetry.
    K0 = 0.5 * (K0 + K0.T)
    worst = 0.0
    worst_at = None
    for z in parameter_grid():
        Kz = model.exact_stiffness(z)
        Kz = 0.5 * (Kz + Kz.T)
        eigenvalues = eigvalsh(Kz, K0, check_finite=True)
        deviation = float(np.max(np.abs(eigenvalues - 1.0)))
        if deviation > worst:
            worst, worst_at = deviation, z
    return worst, worst_at


def parse_korn(values):
    result = {}
    for item in values:
        try:
            mesh, value = item.split("=", 1)
            result[mesh.lower()] = float(value)
        except (ValueError, TypeError) as exc:
            raise argparse.ArgumentTypeError(
                f"invalid Korn entry {item!r}; expected NXxNY=positive-value"
            ) from exc
        if not np.isfinite(result[mesh.lower()]) or result[mesh.lower()] <= 0:
            raise argparse.ArgumentTypeError("Korn constants must be positive finite numbers")
    return result


def comparison_bound(rho, j_minus, j_plus):
    """Return the theorem's sufficient comparison bound, or infinity."""
    if rho >= 1.0:
        return float("inf")
    if j_plus * (1.0 + rho) ** 2 >= 2.0:
        return float("inf")
    return max(1.0 - j_minus * (1.0 - rho) ** 2,
               j_plus * (1.0 + rho) ** 2 - 1.0)


def run_one(mesh, box, family, korn):
    nx, ny = (int(v) for v in mesh.lower().split("x"))
    C.NY = ny
    model = PropF(nx, tuple(box), family)
    geometry = sampled_geometry(model)
    true_theta, true_at = sampled_true_stiffness_deviation(model)

    row = {
        "mesh": mesh.lower(),
        "family": family,
        "box_halfwidths": list(map(float, box)),
        "mu0_scale": float(box[0]),
        "mu1_scale": float(box[1]),
        **geometry,
        "sampled_true_theta": true_theta,
        "sampled_true_theta_at": true_at,
        "korn_constant_input": korn,
        "kappa_D": KAPPA_D,
        "sqrt_kappa_D": float(np.sqrt(KAPPA_D)),
        "rho": None,
        "korn_theta_sufficient_bound": None,
        "status": "KORN_CONSTANT_NOT_SUPPLIED",
    }
    if korn is not None:
        rho = float(np.sqrt(KAPPA_D) * korn * geometry["eta_sampled"])
        theta = comparison_bound(
            rho, geometry["j_minus_sampled"], geometry["j_plus_sampled"]
        )
        row.update({
            "rho": rho,
            "korn_theta_sufficient_bound": theta,
            "status": "SUFFICIENT_GATE_FAILS" if not np.isfinite(theta)
                      else "SUFFICIENT_GATE_PASSES",
        })
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", default="camber+thick",
                        choices=("camber+thick", "camber+camber2", "camber+thick2"))
    parser.add_argument("--meshes", nargs="+", default=("8x2", "16x4"))
    parser.add_argument("--box", nargs=2, type=float, default=(1.5, 0.3),
                        metavar=("CAMBER_HALF_WIDTH", "THICKNESS_HALF_WIDTH"),
                        help="normalized parameter half-widths; Family B maps mu=b*z")
    parser.add_argument("--korn", nargs="*", default=(),
                        help="optional per-mesh inputs, e.g. 8x2=11.8 16x4=12.4")
    parser.add_argument("--json", type=Path, default=None,
                        help="optional path for machine-readable JSON output")
    args = parser.parse_args()

    if len(args.box) != 2 or any(not np.isfinite(v) or v < 0 for v in args.box):
        parser.error("--box requires two finite nonnegative half-widths")
    korn = parse_korn(args.korn)
    rows = []
    for mesh in args.meshes:
        key = mesh.lower()
        rows.append(run_one(mesh, args.box, args.family, korn.get(key)))

    print(f"Family: {args.family}")
    print(f"Source geometry: mu0={args.box[0]:g}*z0, mu1={args.box[1]:g}*z1")
    print(f"Reference dimensions: L={L:g}, H={H:g}; kappa_D={KAPPA_D:.12g}")
    print("Sampling: z in {-1,0,1}^2; all Q4 Gauss points.")
    print("All sampled extrema below are diagnostics, not certified suprema.\n")
    headers = ("mesh", "C_K input", "eta sample", "j-", "j+", "rho",
               "Korn theta", "sampled true theta", "status")
    print(" | ".join(headers))
    print(" | ".join("---" for _ in headers))
    for r in rows:
        def fmt(value):
            if value is None:
                return "—"
            if isinstance(value, float) and not np.isfinite(value):
                return "infinity"
            return f"{value:.6g}" if isinstance(value, (int, float)) else str(value)
        print(" | ".join((
            r["mesh"], fmt(r["korn_constant_input"]), fmt(r["eta_sampled"]),
            fmt(r["j_minus_sampled"]), fmt(r["j_plus_sampled"]),
            fmt(r["rho"]), fmt(r["korn_theta_sufficient_bound"]),
            fmt(r["sampled_true_theta"]), r["status"],
        )))

    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, indent=2, default=str) + "\n",
                             encoding="utf-8")
        print(f"\nWrote {args.json}")


if __name__ == "__main__":
    main()
