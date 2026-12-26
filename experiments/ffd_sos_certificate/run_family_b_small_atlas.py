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
from scipy.linalg import eigh as dense_eigh
from sksparse.cholmod import cho_factor

from family_b import C, PropF, D
from audit_family_b_atlas import _sparse_element_matrix, _korn_estimate, _cell_geometry, _gate


ATLAS = {"1x4": (1, 4), "1x8": (1, 8), "4x4": (4, 4)}
MAX_RELATIVE_EIGENPAIR_RESIDUAL = 1e-6


def json_safe(value):
    """Replace non-finite floats with JSON null recursively."""
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, (float, np.floating)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, (int, np.integer)):
        return int(value)
    return value


def write_strict_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(json_safe(value), indent=2, allow_nan=False) + "\n", encoding="utf-8")


def dense_eigensolver_self_test():
    """Cross-check sparse generalized extremes against dense scipy.linalg.eigh."""
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    K0 = _sparse_element_matrix(model, (0.0, 0.0), "elastic").tocsc()
    K = _sparse_element_matrix(model, (0.37, -0.61), "elastic").tocsc()
    K0 = (0.5 * (K0 + K0.T)).tocsc()
    K = (0.5 * (K + K.T)).tocsc()
    factor = cho_factor(K0, lower=True)
    sparse = generalized_extremes(K, K0, factor)
    dense = dense_eigh(K.toarray(), K0.toarray(), eigvals_only=True, check_finite=True)
    observed = [min(x["lambda"] for x in sparse), max(x["lambda"] for x in sparse)]
    expected = [float(dense[0]), float(dense[-1])]
    errors = [abs(a-b) / max(1.0, abs(b)) for a,b in zip(observed, expected)]
    if max(errors) > 1e-7:
        raise AssertionError(f"sparse/dense generalized eigenvalue mismatch: {observed} vs {expected}")
    return {"status": "PASS", "mesh": "2x1", "sparse_extremes": observed,
            "dense_extremes": expected, "relative_errors": errors}
MESHES = [(40, 4), (80, 8), (160, 16)]


def cell_samples(a, b, n0, n1):
    x0, x1 = -1.0 + 2*a/n0, -1.0 + 2*(a+1)/n0
    y0, y1 = -1.0 + 2*b/n1, -1.0 + 2*(b+1)/n1
    xs = (x0, 0.5*(x0+x1), x1)
    ys = (y0, 0.5*(y0+y1), y1)
    return [(float(x), float(y)) for x in xs for y in ys], (x0, x1, y0, y1)


def generalized_extremes(K, K0, factor, tol=2e-8):
    """Lanczos generalized eigenvalue extremes using a CHOLMOD K0 factor.

    scikit-sparse >=0.5 returns sparse factors from cholesky() and changed
    the factor-object API. cho_factor() provides a permutation-aware solve
    for K0 x=b, which SciPy's generalized Lanczos iteration consumes as Minv.
    """
    n = K.shape[0]
    minv = LinearOperator(
        (n, n), matvec=lambda b: np.asarray(factor.solve(np.asarray(b, dtype=float))),
        dtype=np.float64,
    )
    results = []
    for which in ("SA", "LA"):
        vals, vecs = eigsh(
            K, k=1, M=K0, Minv=minv, which=which, tol=tol,
            maxiter=max(3000, 12*n), ncv=min(n, 24),
        )
        lam = float(vals[0])
        v = np.asarray(vecs[:, 0], dtype=float)
        k0_norm_sq = float(v @ (K0 @ v))
        if not np.isfinite(k0_norm_sq) or k0_norm_sq <= 0.0:
            raise ArithmeticError("Lanczos mode has nonpositive K0 norm")
        v = v / np.sqrt(k0_norm_sq)
        kv, k0v = K @ v, K0 @ v
        residual = float(np.linalg.norm(kv-lam*k0v) /
                         max(np.linalg.norm(kv)+abs(lam)*np.linalg.norm(k0v), 1e-300))
        if not np.isfinite(lam) or not np.isfinite(residual):
            raise ArithmeticError("non-finite generalized eigenvalue or residual")
        if residual > MAX_RELATIVE_EIGENPAIR_RESIDUAL:
            raise ArithmeticError(f"eigenpair residual {residual:.3e} exceeds {MAX_RELATIVE_EIGENPAIR_RESIDUAL:.1e}")
        results.append({"lambda": lam, "vector": v,
                        "K0_norm_squared": float(v @ (K0 @ v)),
                        "residual_relative": residual, "which": which})
    return results


def rotation_cs_ratio(model, z, zc, v):
    """Signed rotation--shear Cauchy--Schwarz ratio on the cell-reference mesh."""
    free0 = 2 * (C.NY + 1)
    full = np.zeros(model.NDOF, dtype=float)
    full[free0:] = np.asarray(v, dtype=float)
    numerator = omega_sq = shear_sq = 0.0
    g = 1.0 / np.sqrt(3.0)
    nx, ny = model.NX, C.NY

    def coordinates(parameter):
        X = np.zeros((model.NDOF // 2, 2), dtype=float)
        mu = model.b * np.asarray(parameter, dtype=float)
        for i in range(nx + 1):
            t = i / nx
            for j in range(ny + 1):
                X[model.nid(i, j)] = model.fam(mu, t, j / ny - 0.5)
        return X

    Xc, Xz = coordinates(zc), coordinates(z)
    for i in range(nx):
        for j in range(ny):
            nodes = (model.nid(i,j), model.nid(i+1,j),
                     model.nid(i+1,j+1), model.nid(i,j+1))
            dofs = np.asarray([d for node in nodes for d in (2*node, 2*node+1)])
            ue = full[dofs].reshape(4, 2)
            for xi in (-g, g):
                for et in (-g, g):
                    dN = 0.25 * np.array([
                        [-(1-et), 1-et, 1+et, -(1+et)],
                        [-(1-xi), -(1+xi), 1+xi, 1-xi],
                    ])
                    Jc = dN @ Xc[list(nodes)]
                    Jz = dN @ Xz[list(nodes)]
                    detJc = float(np.linalg.det(Jc))
                    if not np.isfinite(detJc) or detJc <= 0:
                        raise ArithmeticError("nonpositive cell-reference Gauss Jacobian")
                    A = Jz @ np.linalg.inv(Jc)
                    r = float(A[1, 1])
                    if not np.isfinite(r) or r <= 0:
                        raise ArithmeticError("nonpositive transverse relative stretch")
                    F = ue.T @ np.linalg.solve(Jc, dN).T
                    omega = 0.5 * (F[1, 0] - F[0, 1])
                    gamma = 0.5 * (F[1, 0] + F[0, 1])
                    delta = 1.0 / r - 1.0
                    wq = detJc
                    numerator += wq * omega * gamma * delta
                    omega_sq += wq * omega * omega
                    shear_sq += wq * gamma * gamma * delta * delta

    if not all(np.isfinite(x) for x in (numerator, omega_sq, shear_sq)):
        raise ArithmeticError("non-finite rotation--shear quadrature sum")
    if omega_sq == 0.0 or shear_sq == 0.0:
        return {
            "R": None, "status": "ABSTAIN_ZERO_DENOMINATOR_FACTOR",
            "rotation_squared_integral": omega_sq,
            "shear_thickness_squared_integral": shear_sq,
            "cross_integral": numerator,
        }
    ratio = abs(numerator) / (np.sqrt(omega_sq) * np.sqrt(shear_sq))
    if not np.isfinite(ratio) or ratio > 1.0 + 1e-10:
        raise ArithmeticError(f"rotation--shear Cauchy--Schwarz check failed: R={ratio}")
    ratio = min(1.0, float(ratio))
    return {
        "R": ratio, "status": "COMPUTED",
        "rotation_squared_integral": float(omega_sq),
        "shear_thickness_squared_integral": float(shear_sq),
        "cross_integral": float(numerator),
        "cs_bound_check": bool(ratio <= 1.0 + 1e-10),
    }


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
                factor = cho_factor(K0, lower=True)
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
                    worst_mode = lo if abs(lo["lambda"]-1) >= abs(hi["lambda"]-1) else hi
                    if worst_for_rotation is None or local_theta > worst_for_rotation["theta"]:
                        worst_for_rotation = {
                            "theta": local_theta, "z": list(z), "atlas": atlas,
                            "cell": [ia, ib], "reference_z": list(center),
                            "mode_end": worst_mode["which"],
                            "lambda_extreme": worst_mode["lambda"],
                            "eigenpair_residual_relative": worst_mode["residual_relative"],
                            "vector": worst_mode["vector"].tolist(),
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
    mode = worst_for_rotation
    ratio = rotation_cs_ratio(
        model, mode["z"], mode["reference_z"], np.asarray(mode.pop("vector"))
    )
    rotation = {
        "mesh": f"{nx}x{ny}", **ratio,
        "worst_sample": {
            "z": mode["z"], "atlas": mode["atlas"], "cell": mode["cell"],
            "reference_z": mode["reference_z"],
            "theta": mode["theta"], "mode_end": mode["mode_end"],
            "lambda_extreme": mode["lambda_extreme"],
            "eigenpair_residual_relative": mode["eigenpair_residual_relative"],
        },
        "coordinate_choice": "beam-aligned; r=A[1,1]=e2^T A e2",
        "quadrature": "2x2 Gauss per Q4 element; reference weight det(J_cell_reference) times natural Gauss weight 1",
    }
    return mesh_row, cells_out, rotation, residuals


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json", type=Path, required=True)
    p.add_argument("--self-test", action="store_true", help="run the small dense/sparse eigenvalue cross-check and exit")
    p.add_argument("--meshes", nargs="+", default=[f"{x}x{y}" for x,y in MESHES])
    p.add_argument("--box", nargs=2, type=float, default=[1.5, 0.3])
    a = p.parse_args()
    if a.self_test:
        print(json.dumps(dense_eigensolver_self_test(), indent=2, allow_nan=False), flush=True)
        return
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
            "eigensolver": "CHOLMOD sparse Cholesky + Lanczos SA and LA; small-mesh dense cross-check required",
            "max_relative_eigenpair_residual": MAX_RELATIVE_EIGENPAIR_RESIDUAL,
            "json_nonfinite_policy": "non-finite numerical values are serialized as null; strict JSON",
            "kappa_D": kappa,
            "atlas_divisions": {k: list(v) for k,v in ATLAS.items()},
            "atlas_cell_count_interpretation": "FIXED_BY_CONSTRUCTION_NOT_EMPIRICAL_REFINEMENT_EVIDENCE",
            "decision_criteria": {
                "atlas_stands": "every sampled cell theta < 1; cell counts are fixed by construction and are not independent refinement evidence",
                "rotation_theory": "R <= 0.25 and stable under refinement",
                "h_independence_falls": "decisive quantities grow without saturation",
            },
            "interpretation": "sampled numerical evidence only; no global/continuous bound",
            "rotation_alignment_definition_verbatim": "Exact definitions, at each Gauss point of the reference configuration: Take the worst sampled mode v, normalised by v^T K0 v = 1, and let F = grad u be its reference displacement gradient. Decompose F = [[F11,F12],[F21,F22]], omega = (F21-F12)/2, gamma = (F21+F12)/2. The factor r is the local thickness stretch of the morphing map relative to the cell reference: A = J(z) J(z_c)^(-1), r = A_22 in beam coordinates; if element coordinates are not beam-aligned, r = e2^T A e2 with e2 the through-thickness direction in reference coordinates. The ratio is R = |integral_{Omega_0} omega gamma (1/r-1) dX| / (sqrt(integral_{Omega_0} omega^2 dX) * sqrt(integral_{Omega_0} gamma^2 (1/r-1)^2 dX)), implemented as Gauss quadrature sums with reference Jacobian weights: R = |sum_q w_q omega_q gamma_q (1/r_q-1)| / (sqrt(sum_q w_q omega_q^2) * sqrt(sum_q w_q gamma_q^2 (1/r_q-1)^2)). omega and gamma are signed scalars, so cancellation of omega gamma (1/r-1) across the domain is retained. R is in [0,1] by construction. R near 1 means rotation and shear align and the cross term saturates its Cauchy-Schwarz bound; R <= 0.25 stable across meshes indicates factor-4 headroom. Report one R per mesh at the worst sampled point of the full box, with point, cell, lambda extreme, and eigenpair residual. Mark ABSTAIN only if either denominator factor vanishes.",
            "rotation_coordinate_convention": "beam-aligned element coordinates; e2 is the through-thickness reference direction; r=A[1,1]",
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
        write_strict_json(a.json, result)
        print(f"{spec}: atlas measurements checkpointed to {a.json}", flush=True)
    print(f"Wrote {a.json}", flush=True)


if __name__ == "__main__":
    main()
