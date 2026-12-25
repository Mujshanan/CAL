"""Matched global/local cubic Q8 trial-field comparison (diagnostic only)."""
from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.stats import qmc

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from q8_volume_cubic import (  # noqa: E402
    D, GAUSS_3, GAUSS_W3, Q8TaperedBeamFE,
    evaluate_monomial_basis, total_degree_exponents,
)


def feasible_sobol(model, power=8, seed=20261226):
    d = model.m - 1
    raw = 2.0 * qmc.Sobol(d=d, scramble=True, seed=seed).random_base2(power) - 1.0
    points = [np.zeros(d)]
    points.extend(y for y in raw if model.feasible(y))
    return np.asarray(points, dtype=float)


def local_supports(model):
    """Local independent-variable supports at each Q8 node's x coordinate.

    If the eliminated physical control is active, its nullspace expression
    couples all independent coordinates; that node correctly gets a global
    support rather than an artificially sparse one.
    """
    d = model.m - 1
    spacing = 1.0 / (model.m + 1)
    centers = np.arange(1, model.m + 1, dtype=float) / (model.m + 1)
    result = []
    for ix, _iy in model.node_grid:
        t = ix / (2 * model.nx)
        physical = [j for j, c in enumerate(centers) if abs(t-c) <= spacing + 1e-14]
        if d in physical:
            result.append(tuple(range(d)))
        else:
            result.append(tuple(j for j in physical if j < d))
    return result


def fit_fields(model, points):
    d = model.m - 1
    exponents = total_degree_exponents(d, 3)
    X = np.vstack([evaluate_monomial_basis(y, exponents) for y in points])
    if np.linalg.matrix_rank(X) != len(exponents):
        raise RuntimeError("common Sobol design is rank deficient for global cubic fit")
    targets = np.vstack([model.solve(model.independent_coordinates(y)) for y in points])
    global_coef, *_ = np.linalg.lstsq(X, targets, rcond=None)
    global_resid = np.linalg.norm(X @ global_coef-targets) / max(np.linalg.norm(targets), 1e-300)

    supports = local_supports(model)
    groups = defaultdict(list)
    for node, support in enumerate(supports):
        groups[support].extend((model.free_index[2*node+c], c) for c in (0, 1)
                               if 2*node+c in model.free_index)
    # Each local support gets its own total-degree-three polynomial. Fits are
    # grouped by support so one least-squares solve handles many displacement DOFs.
    local_coef = {}
    local_terms = {}
    for support, entries in groups.items():
        exps = total_degree_exponents(max(1, len(support)), 3) if support else ((),)
        if support:
            design = np.vstack([
                evaluate_monomial_basis(y[list(support)], exps) for y in points
            ])
        else:
            design = np.ones((len(points), 1))
        cols = [dof for dof, _component in entries]
        coef, *_ = np.linalg.lstsq(design, targets[:, cols], rcond=None)
        for k, dof in enumerate(cols):
            local_coef[dof] = (support, exps, coef[:, k].copy())
            local_terms[support] = len(exps)
    local_pred = np.zeros_like(targets)
    for dof, (support, exps, coef) in local_coef.items():
        for i, y in enumerate(points):
            q = evaluate_monomial_basis(y[list(support)], exps) if support else np.ones(1)
            local_pred[i, dof] = q @ coef
    local_resid = np.linalg.norm(local_pred-targets) / max(np.linalg.norm(targets), 1e-300)

    def global_eval(y):
        return evaluate_monomial_basis(y, exponents) @ global_coef

    def local_eval(y):
        out = np.zeros(len(model.free))
        for dof, (support, exps, coef) in local_coef.items():
            q = evaluate_monomial_basis(y[list(support)], exps) if support else np.ones(1)
            out[dof] = q @ coef
        return out

    return global_eval, local_eval, {
        "global_terms_per_dof": len(exponents),
        "local_terms_by_support_size": {
            str(len(s)): sorted(set([n for key, n in local_terms.items() if len(key) == len(s)]))
            for s in sorted(set(local_terms), key=len)
        },
        "local_support_histogram_nodes": {
            str(k): sum(len(s) == k for s in supports)
            for k in sorted(set(map(len, supports)))
        },
        "global_fit_relative_residual": float(global_resid),
        "local_fit_relative_residual": float(local_resid),
    }


def element_energy_terms(model, z, v_free):
    full = np.zeros(model.ndof)
    full[model.free] = v_free
    coords = model.coordinates(z)
    energies = []
    for nodes in model.elements:
        Xe = coords[list(nodes)]
        ue = full[np.array([d for node in nodes for d in (2*node, 2*node+1)])]
        Ke = np.zeros((16, 16))
        for xi, wx in zip(GAUSS_3, GAUSS_W3):
            for eta, wy in zip(GAUSS_3, GAUSS_W3):
                dN = model_q8_derivatives(xi, eta)
                J = dN @ Xe
                det = float(np.linalg.det(J))
                grad = np.linalg.solve(J, dN)
                B = np.zeros((3, 16))
                B[0, 0::2] = grad[0]
                B[1, 1::2] = grad[1]
                B[2, 0::2] = grad[1]
                B[2, 1::2] = grad[0]
                Ke += B.T @ D @ B * det * wx * wy
        energies.append(float(ue @ Ke @ ue))
    return np.asarray(energies)


def model_q8_derivatives(xi, eta):
    from q8_volume_cubic import q8_shape_derivatives
    return q8_shape_derivatives(xi, eta)


def project_feasible(model, y):
    """Project optimizer probes into a slightly shrunken feasible slab.

    The interior margin avoids roundoff placing the reconstructed dependent
    physical control just outside [-1,1] after box clipping.
    """
    from scipy.optimize import LinearConstraint

    target = np.asarray(y, dtype=float)
    d = model.m - 1
    coeffs, lower, upper = model.feasible_affine_slab()
    a = np.asarray([float(v) for v in coeffs])
    lower, upper = float(lower), float(upper)
    margin = min(1e-9, 0.01*(upper-lower))
    result = minimize(
        lambda x: 0.5 * float((x-target) @ (x-target)),
        x0=np.zeros(d),
        jac=lambda x: x-target,
        method="SLSQP",
        bounds=[(-1.0, 1.0)]*d,
        constraints=[LinearConstraint(a.reshape(1, -1),
                                       lower+margin, upper-margin)],
        options={"maxiter": 300, "ftol": 1e-13},
    )
    if not result.success:
        raise ValueError(f"box-slab projection failed: {result.message}")
    candidate = np.clip(result.x, -1.0, 1.0)
    if not model.feasible(candidate):
        affine_value = float(a @ candidate)
        raise ValueError(
            "projected probe violates reconstructed physical bounds: "
            f"affine={affine_value:.17g}, slab=[{lower:.17g},{upper:.17g}]"
        )
    return candidate

def slab_corners(model):
    """Vertices of [-1,1]^d intersected with the exact affine slab, numerically."""
    coeffs, lo, hi = model.feasible_affine_slab()
    a = np.asarray([float(x) for x in coeffs])
    lo, hi = float(lo), float(hi)
    d = len(a)
    vertices = []
    # Cube vertices lying in the slab.
    for mask in range(1 << d):
        y = np.array([1.0 if mask & (1 << j) else -1.0 for j in range(d)])
        s = a @ y
        if lo-1e-10 <= s <= hi+1e-10:
            vertices.append(y)
    # Intersections of each slab face with cube edges.
    for free in range(d):
        fixed = [j for j in range(d) if j != free]
        for mask in range(1 << (d-1)):
            y = np.zeros(d)
            for bit, j in enumerate(fixed):
                y[j] = 1.0 if mask & (1 << bit) else -1.0
            if abs(a[free]) < 1e-15:
                continue
            for bound in (lo, hi):
                y[free] = (bound - a[fixed] @ y[fixed]) / a[free]
                if -1-1e-10 <= y[free] <= 1+1e-10:
                    vertices.append(np.clip(y, -1, 1))
    unique = {}
    for y in vertices:
        unique[tuple(np.round(y, 12))] = y
    return list(unique.values())


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parameters", type=int, default=6)
    p.add_argument("--ny", type=int, default=2)
    p.add_argument("--amplitude", type=float, default=0.30)
    p.add_argument("--sobol-power", type=int, default=8)
    p.add_argument("--starts-per-field", type=int, default=5)
    args = p.parse_args()
    if args.parameters != 6:
        raise SystemExit("the initial matched comparison is fixed at m=6")
    start = time.perf_counter()
    model = Q8TaperedBeamFE(nx=args.parameters+1, ny=args.ny,
                            m=args.parameters, amplitude=args.amplitude)
    training_points = feasible_sobol(model, args.sobol_power, seed=20261226)
    # Independent validation sequence: both fields are assessed on precisely
    # the same held-out feasible points, avoiding in-sample minimum bias.
    points = feasible_sobol(model, max(6, args.sobol_power-1), seed=20261227)
    global_eval, local_eval, fit = fit_fields(model, training_points)
    # One common feasible incumbent selected from the training sequence.
    compliance = np.array([
        model.compliance(model.independent_coordinates(y)) for y in training_points
    ])
    incumbent_index = int(np.argmin(compliance))
    incumbent = training_points[incumbent_index]
    incumbent_upper = float(compliance[incumbent_index])

    def g_at(field, y, with_terms=False):
        z = model.independent_coordinates(y)
        v = field(y)
        K = model.stiffness(z)
        value = float(2*model.load @ v - v @ K @ v)
        if with_terms:
            terms = element_energy_terms(model, z, v)
            return value, terms
        return value

    corners = slab_corners(model)
    reports = {}
    for name, field in (("global", global_eval), ("local", local_eval)):
        sample_g = np.array([g_at(field, y) for y in points])
        sample_terms = np.vstack([
            g_at(field, y, with_terms=True)[1] for y in points
        ])
        rho = float(np.sum(np.min(sample_terms, axis=0)) /
                    max(np.min(np.sum(sample_terms, axis=1)), 1e-300))
        starts = [incumbent, points[int(np.argmin(sample_g))]]
        corner_scores = sorted(((g_at(field, y), y) for y in corners),
                               key=lambda item: item[0])
        starts.extend(y for _score, y in corner_scores[:max(0, args.starts_per_field-2)])
        optimized = []
        a, lower, upper = model.feasible_affine_slab()
        a = np.asarray([float(x) for x in a])
        constraints = [
            {"type": "ineq", "fun": lambda y: float(upper)-a @ y},
            {"type": "ineq", "fun": lambda y: a @ y-float(lower)},
        ]
        for x0 in starts[:args.starts_per_field]:
            # SLSQP finite-difference probes can step a few ulps outside the
            # dependent-control slab. Evaluate the objective only at a
            # projected feasible point, preserving the original box constraints.
            result = minimize(
                lambda y: g_at(field, project_feasible(model, y)),
                x0=project_feasible(model, x0), method="SLSQP",
                bounds=[(-1, 1)]*(args.parameters-1),
                constraints=constraints,
                options={"maxiter": 80, "ftol": 1e-9},
            )
            candidate = project_feasible(model, result.x)
            optimized.append(float(g_at(field, candidate)))
        empirical_min = min([float(np.min(sample_g))] + optimized)
        reports[name] = {
            "sample_min_g": float(np.min(sample_g)),
            "sample_argmin": points[int(np.argmin(sample_g))].tolist(),
            "adversarial_min_g": empirical_min,
            "optimized_start_count": len(optimized),
            "incumbent_to_empirical_field_slack": (
                incumbent_upper / empirical_min if empirical_min > 0 else None
            ),
            "termwise_incompatibility_slack_sampled": rho,
            "sample_min_g_positive": bool(np.min(sample_g) > 0),
        }
    report = {
        "status": "FLOATING_POINT_DIAGNOSTIC_ONLY_NOT_A_CERTIFICATE",
        "parameters": args.parameters,
        "independent_variables": args.parameters-1,
        "amplitude": args.amplitude,
        "mesh": [model.nx, model.ny],
        "training_sample_count": len(training_points),
        "validation_sample_count": len(points),
        "feasible_slab_corner_count": len(corners),
        "incumbent_sample_index": incumbent_index,
        "incumbent_compliance": incumbent_upper,
        "fit": fit,
        "fields": reports,
        "runtime_seconds": time.perf_counter()-start,
        "limitations": [
            "least-squares coefficients and FE evaluations use floating point",
            "SLSQP minima and Sobol minima are empirical, not global bounds",
            "termwise incompatibility uses the common finite validation sample",
            "the local field uses all free variables wherever the eliminated physical control is active",
        ],
    }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
