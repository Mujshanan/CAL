"""Small, cell-recentred Family B atlas experiment.

Exactly nine parameter samples per cell (four corners, four edge midpoints,
and centre). Generalized extreme eigenvalues are computed by sparse CHOLMOD
Cholesky of each cell-centre reference stiffness and Lanczos on the whitened
operator. Numerical experiment only; no continuous-domain certification.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from scipy.sparse.linalg import LinearOperator, eigsh
from sksparse.cholmod import cholesky

from family_b import C, PropF, D
from audit_family_b_atlas import _sparse_element_matrix, _korn_estimate, _cell_geometry, _gate


ATLAS = {"1x4": (1, 4), "1x8": (1, 8), "4x4": (4, 4)}
MESHES = [(40, 4), (80, 8), (160, 16)]


def cell_samples(a, b, n0, n1):
    x0, x1 = -1.0 + 2*a/n0, -1.0 + 2*(a+1)/n0
    y0, y1 = -1.0 + 2*b/n1, -1.0 + 2*(b+1)/n1
    xs = (x0, 0.5*(x0+x1), x1)
    ys = (y0, 0.5*(y0+y1), y1)
    return [(float(x), float(y)) for x in xs for y in ys], (x0, x1, y0, y1)


def extreme_pair(K, factor, tol=2e-8):
    """Both spectral ends of L^-1 K L^-T, where K0=L L^T."""
    n = K.shape[0]

    def apply(u):
        v = factor.solve_Lt(np.asarray(u, dtype=float))
        return factor.solve_L(np.asarray(K @ v, dtype=float))

    op = LinearOperator((n, n), matvec=apply, dtype=np.float64)
    out = []
    for which in ("SA", "LA"):
        vals, vecs = eigsh(op, k=1, which=which, tol=tol,
                           maxiter=max(3000, 12*n), ncv=min(n, 24))
        lam = float(vals[0])
        v = factor.solve_Lt(np.asarray(vecs[:, 0], dtype=float))
        kv = K @ v
        k0v = factor.solve_A(np.asarray(K0_global @ v, dtype=float)) if False else None
        # The generalized residual is evaluated by the caller with its K0.
        out.append((lam, v))
    return out


def generalized_extremes(K, K0, factor, tol=2e-8):
    n = K.shape[0]

    def apply(u):
        v = factor.solve_Lt(np.asarray(u, dtype=float))
        return factor.solve_L(np.asarray(K @ v, dtype=float))

    op = LinearOperator((n, n), matvec=apply, dtype=np.float64)
    results = []
    for which in ("SA", "LA"):
        vals, vecs = eigsh(op, k=1, which=which, tol=tol,
                           maxiter=max(3000, 12*n), ncv=min(n, 24))
        lam = float(vals[0])
        v = np.asarray(factor.solve_Lt(np.asarray(vecs[:, 0], dtype=float)))
        kv, k0v = K @ v, K0 @ v
        residual = float(np.linalg.norm(kv-lam*k0v) /
                         max(np.linalg.norm(kv)+abs(lam)*np.linalg.norm(k0v), 1e-300))
        results.append({"lambda": lam, "vector": v,
                        "residual_relative": residual, "which": which})
    return results


def run_mesh(nx, ny, box, kappa):
    C.NY = ny
    model = PropF(nx, tuple(box), "camber+thick")
    free_dofs = len(model.FREE)
    cells_out, residuals = [], []
    atlas_summaries = {}
    worst_for_rotation = None
    t0 = time.perf_counter()

    for atlas, (n0, n1) in ATLAS.items():
        rows = []
        for ia in range(n0):
            for ib in range(n1):
                points, zbox = cell_samples(ia, ib, n0, n1)
                center = (0.5*(zbox[0]+zbox[1]), 0.5*(zbox[2]+zbox[3]))
                K0 = _sparse_element_matrix(model, center, "elastic").tocsc()
                K0 = (0.5*(K0 + K0.T)).tocsc()
                factor = cholesky(K0)
                theta = -1.0
                low_lam, high_lam = float("inf"), -float("inf")
                point_rows = []
                for z in points:
                    K = _sparse_element_matrix(model, z, "elastic").tocsr()
                    K = 0.5*(K + K.T)
                    extremes = generalized_extremes(K, K0, factor)
                    lo = min(extremes, key=lambda x: x["lambda"])
                    hi = max(extremes, key=lambda x: x["lambda"])
                    local_theta = max(abs(lo["lambda"]-1.0), abs(hi["lambda"]-1.0))
                    theta = max(theta, local_theta)
                    low_lam, high_lam = min(low_lam, lo["lambda"]), max(high_lam, hi["lambda"])
                    for item in (lo, hi):
                        residuals.append({
                            "mesh": f"{nx}x{ny}", "atlas": atlas,
                            "cell": [ia, ib], "z": list(z),
                            "end": item["which"], "lambda": item["lambda"],
                            "residual_relative": item["residual_relative"],
                        })
                    point_rows.append({"z": list(z), "theta": local_theta,
                                       "lambda_min": lo["lambda"],
                                       "lambda_max": hi["lambda"]})
                    if worst_for_rotation is None or local_theta > worst_for_rotation["theta"]:
                        worst_for_rotation = {
                            "theta": local_theta, "z": list(z), "atlas": atlas,
                            "cell": [ia, ib], "mode_end": (
                                "SA" if abs(lo["lambda"]-1) >= abs(hi["lambda"]-1) else "LA"
                            ),
                        }
                row = {
                    "atlas": atlas, "cell": [ia, ib], "z_box": list(zbox),
                    "reference_z": list(center), "sample_count": 9,
                    "sampled_true_cell_theta": float(theta),
                    "sampled_lambda_min": float(low_lam),
                    "sampled_lambda_max": float(high_lam),
                    "samples": point_rows,
                }
                rows.append(row)
                cells_out.append({"mesh": f"{nx}x{ny}", **row})
        atlas_summaries[atlas] = {
            "cell_count": len(rows),
            "max_sampled_true_cell_theta": max(r["sampled_true_cell_theta"] for r in rows),
            "all_cells_theta_below_one": all(r["sampled_true_cell_theta"] < 1 for r in rows),
        }

    # Labelled, non-decisive Korn/coefficient-gate diagnostic relative to z=0.
    korn = _korn_estimate(nx, ny)
    eta, jlo, jhi = _cell_geometry(model, (-1.0, 1.0, -1.0, 1.0))
    gate, rho = _gate(eta, jlo, jhi, korn["C_K"], kappa)
    elapsed = time.perf_counter()-t0
    mesh_row = {
        "mesh": f"{nx}x{ny}", "nx": nx, "ny": ny, "free_dofs": free_dofs,
        "elapsed_seconds": elapsed, "atlas_summaries": atlas_summaries,
        "korn_gate_diagnostic_only": {
            "status": "DIAGNOSTIC_NOT_DECISION_CRITERION",
            "C_K_discrete": korn["C_K"],
            "korn_eigenpair_residual_relative": korn["eigenpair_residual_relative"],
            "rho": rho, "theta_gate": gate,
            "expected_to_abstain": not np.isfinite(gate) or gate >= 1,
        },
        "worst_sample_for_rotation": worst_for_rotation,
    }
    # Exact requested integral-weighted R is intentionally not substituted
    # by the previous Frobenius proxy. It awaits the user's omega/gamma/r
    # integrand and normalization definition.
    rotation = {
        "mesh": f"{nx}x{ny}", "R": None,
        "status": "ABSTAIN_MISSING_EXPLICIT_INTEGRAL_DEFINITION",
        "worst_mode_location": worst_for_rotation,
    }
    return mesh_row, cells_out, rotation, residuals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", type=Path, required=True)
    p.add_argument("--meshes", nargs="+", default=[f"{x}x{y}" for x,y in MESHES])
    p.add_argument("--box", nargs=2, type=float, default=[1.5, 0.3])
    a = p.parse_args()
    if [(int(v.split("x")[0]), int(v.split("x")[1])) for v in a.meshes] != MESHES:
        p.error("this registered run is fixed to 40x4, 80x8, 160x16")
    if list(a.box) != [1.5, 0.3]:
        p.error("this registered run is fixed to box half-widths [1.5, 0.3]")
    evals = np.linalg.eigvalsh(np.asarray(D, dtype=float))
    kappa = float(evals[-1]/evals[0])
    result = {
        "header": {
            "family": "Family B camber+thick",
            "parameterization": {"mu0": "1.5*z0", "mu1": "0.3*z1"},
            "normalized_box": [[-1,1],[-1,1]],
            "mesh_sequence": ["40x4","80x8","160x16"],
            "sample_rule": "9 per cell: four corners, four edge midpoints, centre",
            "cell_recentring": "K0 is assembled at each cell centre",
            "eigensolver": "CHOLMOD sparse Cholesky + Lanczos SA and LA",
            "kappa_D": kappa,
            "atlas_divisions": {k: list(v) for k,v in ATLAS.items()},
            "decision_criteria": {
                "atlas_stands": "every sampled cell theta < 1 with constant cell count across meshes",
                "rotation_theory": "R <= 0.25 and stable under refinement",
                "h_independence_falls": "decisive quantities grow without saturation",
            },
            "interpretation": "sampled numerical evidence only; no global/continuous bound",
        },
        "mesh_table": [], "cell_table": [],
        "rotation_alignment_per_mesh": [], "eigenpair_residuals": [],
    }
    for spec in a.meshes:
        nx, ny = map(int, spec.split("x"))
        mesh, cells, rotation, residuals = run_mesh(nx, ny, a.box, kappa)
        result["mesh_table"].append(mesh)
        result["cell_table"].extend(cells)
        result["rotation_alignment_per_mesh"].append(rotation)
        result["eigenpair_residuals"].extend(residuals)
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(result, indent=2, allow_nan=True)+"\n", encoding="utf-8")
        print(f"{spec}: atlas measurements checkpointed to {a.json}", flush=True)
    print(f"Wrote {a.json}", flush=True)


if __name__ == "__main__":
    main()
