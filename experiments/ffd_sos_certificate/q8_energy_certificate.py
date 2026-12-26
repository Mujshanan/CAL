"""Certify a Q8 m4 compliance bracket for the quadrature-discretized model.

The global lower bound uses a fixed rational cubic field, rational interval
Chebyshev majorants, and exact slab Bernstein subdivision. The feasible upper
bound is independently enclosed at the rationalized polished incumbent.
"""
from fractions import Fraction as F
from time import perf_counter
import hashlib
import json
import sys

from q8_exact_quadrature import (
    GAUSS_POINTS, GAUSS_WEIGHTS, exact_element_stiffness, enclose_q15,
)
from q8_volume_cubic import Q8TaperedBeamFE
from q8_energy_polynomial import contract_cofactor_with_trial_field, quadrature_polynomial
from q8_chebyshev_majorant import (
    affine_theta_bound, chebyshev_reciprocal_interval_polynomial,
    polynomial_interval_product, det0_inverse_interval,
    coefficient_midpoint_and_error, q15_affine_ratio, _pscale, _padd,
)
from bernstein_bounds import subdivided_bernstein_slab_bound


# Increment whenever the mathematical assembly semantics change.
_ASSEMBLY_ALGORITHM_VERSION = 2


def _rational_trial_field(exponents, coefficients):
    raw_exponents = tuple(tuple(alpha) for alpha in exponents)
    if (not raw_exponents or len(raw_exponents) != len(coefficients)
            or any(any(not isinstance(k, int) or isinstance(k, bool) for k in alpha)
                   for alpha in raw_exponents)):
        raise ValueError("invalid trial field dimensions or noninteger exponents")
    exponents = raw_exponents
    coefficients = tuple(tuple(F(value) for value in row) for row in coefficients)
    if not coefficients or not coefficients[0]:
        raise ValueError("trial field must have at least one coefficient row and DOF")
    dimension = len(exponents[0])
    if dimension == 0:
        raise ValueError("trial field dimension must be positive")
    if any(len(alpha) != dimension for alpha in exponents):
        raise ValueError("inconsistent exponent dimensions")
    if any(any(k < 0 for k in alpha) for alpha in exponents):
        raise ValueError("trial-field exponents must be nonnegative")
    if len(set(exponents)) != len(exponents):
        raise ValueError("trial-field exponent rows must be unique")
    nfree = len(coefficients[0])
    if any(len(row) != nfree for row in coefficients):
        raise ValueError("inconsistent coefficient row dimensions")
    return exponents, coefficients, nfree


def canonical_frozen_field_fingerprint(source):
    """Return deterministic mathematical inputs, excluding volatile diagnostics."""
    exchange = source.get("exchange_and_incumbent_polish", {})
    exponents = exchange.get("global_exponents")
    coefficients = exchange.get("global_coefficients_decimal_rational")
    if not exponents or not coefficients:
        raise ValueError("frozen field is missing rational polynomial data")
    exponents, coefficients, _ = _rational_trial_field(exponents, coefficients)
    payload = {
        "parameters": source.get("parameters"),
        "independent_variables": source.get("independent_variables"),
        "mesh": source.get("mesh"),
        "amplitude": str(F(str(source.get("amplitude")))),
        "exponents": [list(a) for a in exponents],
        "coefficients": [[str(v) for v in row] for row in coefficients],
    }
    return payload


def _checkpoint_config(exponents, coefficients, nx, ny, m, amplitude,
                       reciprocal_order, geometry_precision, majorant_precision):
    payload = {
        "version": 1, "assembly_algorithm_version": _ASSEMBLY_ALGORITHM_VERSION,
        "exponents": [list(a) for a in exponents],
        "coefficients": [[str(v) for v in row] for row in coefficients],
        "nx": nx, "ny": ny, "m": m, "amplitude": str(F(amplitude)),
        "reciprocal_order": reciprocal_order,
        "geometry_precision": geometry_precision,
        "majorant_precision": majorant_precision,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _write_energy_checkpoint(path, config_hash, next_element, energy_interval,
                             theta_values, point_count):
    from pathlib import Path
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1, "config_sha256": config_hash,
        "next_element": next_element, "point_count": point_count,
        "theta_values": [str(v) for v in theta_values],
        "energy_interval": [
            [list(alpha), str(bounds[0]), str(bounds[1])]
            for alpha, bounds in sorted(energy_interval.items())
        ],
    }
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True) + "\n")
    temporary.replace(target)


def _read_energy_checkpoint(path, config_hash, total_elements):
    from pathlib import Path
    import json
    source = json.loads(Path(path).read_text())
    if source.get("version") != 1 or source.get("config_sha256") != config_hash:
        raise ValueError("checkpoint does not match this exact Q8 assembly configuration")
    next_element = source.get("next_element")
    if not isinstance(next_element, int) or not 0 <= next_element <= total_elements:
        raise ValueError("checkpoint next_element is outside the mesh")
    interval = {}
    for alpha, lo, hi in source.get("energy_interval", []):
        key = tuple(int(v) for v in alpha)
        bounds = (F(lo), F(hi))
        if bounds[0] > bounds[1] or key in interval:
            raise ValueError("checkpoint contains invalid interval coefficients")
        interval[key] = bounds
    theta = [F(v) for v in source.get("theta_values", [])]
    point_count = source.get("point_count")
    if point_count != next_element * 9 or len(theta) != point_count:
        raise ValueError("checkpoint progress counters are inconsistent")
    return next_element, interval, theta, point_count


def build_q8_energy_lower_polynomial(
        trial_exponents, trial_coefficients, nx=5, ny=2, m=4,
        amplitude=F(3, 10), reciprocal_order=5,
        geometry_precision=24, majorant_precision=30,
        element_limit=None, checkpoint_path=None):
    """Return rational G with G(y)<=2 f^T v(y)-v^T K(y)v(y).

    element_limit is for tests/diagnostics only. A global certificate requires
    None so every element and all nine Gauss points are included.
    """
    exponents, coefficients, nfree = _rational_trial_field(
        trial_exponents, trial_coefficients
    )
    if len(exponents[0]) != m-1:
        raise ValueError("trial field dimension must be m-1")
    model = Q8TaperedBeamFE(nx=nx, ny=ny, m=m, amplitude=float(amplitude))
    if len(model.free) != nfree:
        raise ValueError("trial field free-DOF count does not match Q8 model")
    if element_limit is not None and not 1 <= element_limit <= len(model.elements):
        raise ValueError("invalid element_limit")

    slab_coefficients, slab_lower, slab_upper = model.feasible_affine_slab()
    feasible_slab = (slab_coefficients, slab_lower, slab_upper)

    assembly_started = perf_counter()
    total_elements = len(model.elements)
    elements_to_process = total_elements if element_limit is None else element_limit
    config_hash = _checkpoint_config(
        exponents, coefficients, nx, ny, m, amplitude, reciprocal_order,
        geometry_precision, majorant_precision,
    )
    energy_interval, theta_values, point_count = {}, [], 0
    start_element = 0
    if checkpoint_path and __import__("pathlib").Path(checkpoint_path).exists():
        start_element, energy_interval, theta_values, point_count = _read_energy_checkpoint(
            checkpoint_path, config_hash, total_elements
        )
    stop_element = min(elements_to_process, total_elements)
    if start_element > stop_element:
        raise ValueError("checkpoint is beyond requested element limit")
    for element_index in range(start_element, stop_element):
        nodes = model.elements[element_index]
        ex, ey = divmod(element_index, ny)
        local_free = [
            model.free_index.get(int(dof))
            for node in nodes for dof in (2*node, 2*node+1)
        ]
        for qx, xi in enumerate(GAUSS_POINTS):
            for qy, eta in enumerate(GAUSS_POINTS):
                det, W, _N = quadrature_polynomial(
                    nx, ny, m, amplitude, ex, ey, xi, eta,
                    build_numerator=False,
                )
                t_poly, det0 = q15_affine_ratio(det)
                theta = affine_theta_bound(
                    t_poly, geometry_precision, slab=feasible_slab
                )
                p_interval, _tail_upper = chebyshev_reciprocal_interval_polynomial(
                    t_poly, theta, reciprocal_order, majorant_precision
                )
                numerator = contract_cofactor_with_trial_field(
                    W, exponents, coefficients, local_free
                )
                product_interval = polynomial_interval_product(
                    numerator, p_interval, geometry_precision
                )
                inv_det0 = det0_inverse_interval(det0, geometry_precision)
                weight = GAUSS_WEIGHTS[qx]*GAUSS_WEIGHTS[qy]
                scale = (inv_det0[0]*weight, inv_det0[1]*weight)
                energy_interval = _padd(
                    energy_interval, _pscale(product_interval, scale)
                )
                theta_values.append(theta)
                point_count += 1
        # Emit durable per-element timing so CI logs distinguish assembly cost
        # from the later Bernstein subdivision stage.
        elapsed = perf_counter() - assembly_started
        if checkpoint_path:
            _write_energy_checkpoint(checkpoint_path, config_hash, element_index + 1,
                                     energy_interval, theta_values, point_count)
        print(f"Q8 assembly progress: element={element_index + 1}/{total_elements} "
              f"quadrature_points={point_count} elapsed_seconds={elapsed:.3f} "
              f"interval_coefficients={len(energy_interval)}", flush=True)

    assembly_seconds = perf_counter() - assembly_started
    energy_midpoint, energy_error = coefficient_midpoint_and_error(energy_interval)

    # Exact unit point load is -1 at the final free vertical DOF.
    nonzero_loads = [(i, F(str(value))) for i, value in enumerate(model.load)
                     if value != 0]
    if len(nonzero_loads) != 1 or nonzero_loads[0][1] != -1:
        raise ArithmeticError("expected the exact unit point load -1")
    load_index, load_value = nonzero_loads[0]
    linear = {}
    for alpha, row in zip(exponents, coefficients):
        value = 2*load_value*row[load_index]
        if value:
            linear[alpha] = linear.get(alpha, F(0))+value

    # U_hat + sum radii is pointwise above the enclosed energy on the cube.
    lower = dict(linear)
    for alpha, value in energy_midpoint.items():
        lower[alpha] = lower.get(alpha, F(0))-value
    zero = (0,)*(m-1)
    lower[zero] = lower.get(zero, F(0))-energy_error
    lower = {alpha: value for alpha, value in lower.items() if value}

    return {
        "lower_polynomial": lower,
        "energy_midpoint_polynomial": energy_midpoint,
        "energy_uniform_coefficient_error": energy_error,
        "energy_interval_coefficient_count": len(energy_interval),
        "assembly_seconds": assembly_seconds,
        "quadrature_points_used": point_count,
        "elements_used": point_count // 9,
        "global_complete_assembly": point_count == total_elements * 9,
        "theta_min": min(theta_values) if theta_values else F(0),
        "theta_max": max(theta_values) if theta_values else F(0),
        "maximum_total_degree": max(map(sum, lower), default=0),
        "model": model,
    }


def certify_q8_slab_lower_bound(build_result, target=F(0), max_depth=8,
                                  checkpoint_path=None):
    """Run exact Bernstein subdivision on the original volume-equality slab."""
    if not build_result["global_complete_assembly"]:
        raise ValueError("partial element assembly cannot be a global certificate")
    model = build_result["model"]
    coefficients, lower, upper = model.feasible_affine_slab()
    bernstein_started = perf_counter()
    result = subdivided_bernstein_slab_bound(
        build_result["lower_polynomial"], [(-1, 1)]*(model.m-1),
        coefficients, lower, upper, target=target, max_depth=max_depth,
        checkpoint_path=checkpoint_path,
    )
    bernstein_seconds = perf_counter() - bernstein_started
    return {
        "bernstein_seconds": bernstein_seconds,
        "lower_bound": result.lower_bound,
        "target_met": result.certified,
        "leaf_count": len(result.leaves),
        "pruned_box_count": result.pruned_boxes,
        "max_depth": max((leaf.depth for leaf in result.leaves), default=0),
        "lower_bound_valid": True,
        "positive_lower_bound_proved": result.lower_bound > 0,
        "bernstein_target_met": result.certified,
        "certified": True,  # compatibility alias: the returned lower bound is valid
    }



def _sqrt_upper_rational(value, scale=10**12):
    """Rational upper enclosure of sqrt(value), using integer arithmetic."""
    from math import isqrt
    if value < 0:
        raise ValueError("square-root argument must be nonnegative")
    scaled = (value.numerator*scale*scale + value.denominator-1)//value.denominator
    root = isqrt(scaled)
    if root*root < scaled:
        root += 1
    return F(root, scale)


def q8_stiffness_interval(model, controls, decimal_places=24):
    """Assemble a free Q8 stiffness enclosure at exact feasible controls."""
    nfree = len(model.free)
    free_index = {int(dof): i for i, dof in enumerate(model.free)}
    matrix = [[(F(0), F(0)) for _ in range(nfree)] for _ in range(nfree)]
    controls = tuple(F(value) for value in controls)
    if len(controls) != model.m or any(not -1 <= value <= 1 for value in controls):
        raise ValueError("controls must satisfy the original physical box")
    if sum((c*z for c, z in zip(model.volume_coefficients, controls)), F(0)) != 0:
        raise ValueError("controls must satisfy the exact volume equality")
    for element_index, nodes in enumerate(model.elements):
        ex, ey = divmod(element_index, model.ny)
        local = exact_element_stiffness(
            model.nx, model.ny, model.m, F(str(model.amplitude)), controls, ex, ey
        )
        enclosed = [[enclose_q15(value, decimal_places) for value in row]
                    for row in local]
        dofs = [int(dof) for node in nodes for dof in (2*node, 2*node+1)]
        for i, global_i in enumerate(dofs):
            if global_i not in free_index:
                continue
            row = free_index[global_i]
            for j, global_j in enumerate(dofs):
                if global_j not in free_index:
                    continue
                col = free_index[global_j]
                lo, hi = enclosed[i][j]
                old_lo, old_hi = matrix[row][col]
                matrix[row][col] = (old_lo+lo, old_hi+hi)
    return matrix


def certified_q8_compliance_upper(model, trial, controls,
                                    decimal_places=24,
                                    inverse_decimals=12):
    """Certify compliance at exact feasible controls using interval stiffness."""
    import numpy as np

    K = q8_stiffness_interval(model, controls, decimal_places)
    n = len(K)
    midpoint = [[(K[i][j][0]+K[i][j][1])/2 for j in range(n)]
                for i in range(n)]
    inverse_float = np.linalg.inv(np.array(
        [[float(value) for value in row] for row in midpoint], dtype=float
    ))
    scale = 10**inverse_decimals
    B = [[F(int(round(float(inverse_float[i, j])*scale)), scale)
          for j in range(n)] for i in range(n)]

    # Prove ||I-BK||_2 <= ||I-BK||_F < 1.
    delta_sq = F(0)
    for i in range(n):
        for j in range(n):
            product_interval = (F(0), F(0))
            for k in range(n):
                lo, hi = K[k][j]
                b = B[i][k]
                terms = (b*lo, b*hi)
                product_interval = (
                    product_interval[0]+min(terms),
                    product_interval[1]+max(terms),
                )
            residual = (
                (F(1) if i == j else F(0))-product_interval[1],
                (F(1) if i == j else F(0))-product_interval[0],
            )
            delta_sq += max(abs(residual[0]), abs(residual[1]))**2
    delta = _sqrt_upper_rational(delta_sq)
    if delta >= 1:
        raise ArithmeticError(
            f"Q8 approximate inverse failed interval validation: delta={delta}"
        )

    bnorm_sq = sum((value*value for row in B for value in row), F(0))
    bnorm_upper = _sqrt_upper_rational(bnorm_sq)

    residual = []
    for i in range(n):
        load = F(str(float(model.load[i])))
        lo_total = hi_total = load
        for j in range(n):
            klo, khi = K[i][j]
            value = trial[j]
            products = (klo*value, khi*value)
            lo_total -= max(products)
            hi_total -= min(products)
        residual.append((lo_total, hi_total))
    residual_norm_sq_upper = sum(
        max(abs(lo), abs(hi))**2 for lo, hi in residual
    )

    energy_lower = F(0)
    for i in range(n):
        for j in range(n):
            value = trial[i]*trial[j]
            lo, hi = K[i][j]
            products = (lo*value, hi*value)
            energy_lower += min(products)

    work = sum(
        (F(str(float(model.load[i])))*trial[i] for i in range(n)), F(0)
    )
    # K^{-1} = (I - (I-BK))^{-1} B.  Thus the residual energy is
    # r^T B r plus a rigorously bounded Neumann correction.  This avoids
    # multiplying the entire residual norm by a global ||K^{-1}|| bound.
    # The interval residuals above are componentwise enclosures.  Bound
    # |r^T B r - r_mid^T B r_mid| by expanding interval products exactly.
    base_lo = base_hi = F(0)
    for i in range(n):
        for j in range(n):
            terms = [ri*b*rj for ri in residual[i] for b in (B[i][j],)
                     for rj in residual[j]]
            base_lo += min(terms)
            base_hi += max(terms)
    correction = bnorm_upper * delta/(1-delta) * residual_norm_sq_upper
    residual_energy_upper = base_hi + correction
    inverse_norm_upper = bnorm_upper/(1-delta)
    compliance_upper = 2*work-energy_lower + residual_energy_upper
    return {
        "compliance_upper": compliance_upper,
        "energy_lower": energy_lower,
        "load_work": work,
        "residual_norm_sq_upper": residual_norm_sq_upper,
        "residual_energy_base_upper": base_hi,
        "residual_energy_neumann_correction": correction,
        "residual_energy_upper": residual_energy_upper,
        "inverse_norm_upper": inverse_norm_upper,
        "inverse_residual_norm_upper": delta,
        "stiffness_interval_decimal_places": decimal_places,
    }


def trial_field_at_coordinates(exponents, coefficients, y):
    """Evaluate a rational polynomial trial vector exactly at rational y."""
    point = tuple(F(value) for value in y)
    if not exponents or len(exponents) != len(coefficients):
        raise ValueError("invalid trial-field dimensions")
    if any(len(alpha) != len(point) for alpha in exponents):
        raise ValueError("trial-field point dimension mismatch")
    nfree = len(coefficients[0])
    if any(len(row) != nfree for row in coefficients):
        raise ValueError("inconsistent trial-field coefficient rows")
    result = []
    for j in range(nfree):
        value = F(0)
        for alpha, row in zip(exponents, coefficients):
            monomial = F(1)
            for coordinate, power in zip(point, alpha):
                monomial *= coordinate**power
            value += F(row[j])*monomial
        result.append(value)
    return tuple(result)


def trial_field_at_zero(exponents, coefficients, dimension):
    """Backward-compatible exact evaluation of the trial field at y=0."""
    return trial_field_at_coordinates(exponents, coefficients, (F(0),)*dimension)


def _fraction_strings(values):
    return [str(F(value)) for value in values]


def main():
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True,
                        help="frozen Q8 global/local comparison JSON")
    parser.add_argument("--output", default="q8-m4-energy-certificate.json")
    parser.add_argument("--max-depth", type=int, default=4)
    parser.add_argument("--target", default="0",
                        help="Bernstein target as an exact rational string")
    parser.add_argument("--checkpoint", default=None,
                        help="optional exact per-element assembly checkpoint JSON")
    parser.add_argument("--bernstein-checkpoint", default=None,
                        help="optional resumable exact Bernstein frontier checkpoint")
    args = parser.parse_args()

    # Exact interval coefficients can produce rational numerators/denominators
    # longer than Python 3.11's defensive 4,300-digit conversion limit. The
    # certificate serializes these internally generated values exactly.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)

    source = json.loads(Path(args.input).read_text())
    exchange = source.get("exchange_and_incumbent_polish", {})
    if source.get("status") != "FLOATING_POINT_DIAGNOSTIC_ONLY_NOT_A_CERTIFICATE":
        raise ValueError("unexpected source diagnostic status")
    if (source.get("parameters") != 4 or source.get("independent_variables") != 3
            or source.get("mesh") != [5, 2]
            or F(str(source.get("amplitude"))) != F(3, 10)):
        raise ValueError("source must be the m=4, amplitude=0.30, 5x2 Q8 case")
    exponents = exchange.get("global_exponents")
    coefficients = exchange.get("global_coefficients_decimal_rational")
    if not exponents or not coefficients or len(exponents) != 20:
        raise ValueError("missing final exchanged cubic field")
    if len(coefficients) != 20 or any(len(row) != 80 for row in coefficients):
        raise ValueError("frozen field must have 20 monomials and 80 free DOFs")
    if len(exchange.get("polished_incumbent_y_decimal_rational", [])) != 3:
        raise ValueError("missing rationalized feasible incumbent coordinates")
    if exchange.get("rationalized_incumbent_exact_volume_residual") != "0":
        raise ValueError("source incumbent does not have exact zero volume residual")

    built = build_q8_energy_lower_polynomial(
        exponents, coefficients, nx=5, ny=2, m=4, amplitude=F(3, 10),
        reciprocal_order=5, geometry_precision=24, majorant_precision=30,
        element_limit=None, checkpoint_path=args.checkpoint,
    )
    if not built["global_complete_assembly"] or built["quadrature_points_used"] != 90:
        raise ArithmeticError("full Q8 assembly must contain all 10x9 quadrature points")
    bound = certify_q8_slab_lower_bound(
        built, target=F(args.target), max_depth=args.max_depth,
        checkpoint_path=args.bernstein_checkpoint,
    )
    trial_y = tuple(F(value) for value in exchange["polished_incumbent_y_decimal_rational"])
    trial_z = built["model"].independent_coordinates(trial_y)
    if (not built["model"].feasible(trial_y)
            or any(not -1 <= value <= 1 for value in trial_z)):
        raise ValueError("rationalized incumbent is outside the exact feasible domain")
    trial_at_incumbent = trial_field_at_coordinates(exponents, coefficients, trial_y)
    upper = certified_q8_compliance_upper(
        built["model"], trial_at_incumbent, trial_z,
        decimal_places=24, inverse_decimals=12
    )
    if bound["lower_bound"] > upper["compliance_upper"]:
        raise ArithmeticError("Q8 global lower bound exceeds certified feasible upper bound")
    relative_gap = (
        (upper["compliance_upper"]-bound["lower_bound"])/bound["lower_bound"]
        if bound["lower_bound"] > 0 else None
    )
    report = {
        "status": (
            "GLOBAL_Q8_POSITIVE_LOWER_BOUND_CERTIFIED"
            if bound["lower_bound"] > 0
            else "GLOBAL_Q8_BRACKET_VALID_BUT_LOWER_BOUND_NONPOSITIVE"
        ),
        "source_status": source["status"],
        "parameters": 4,
        "independent_variables": 3,
        "amplitude": "3/10",
        "mesh": [5, 2],
        "trial_field": "final exchanged global cubic field, rational coefficients from diagnostic artifact",
        "trial_monomials": len(exponents),
        "trial_coefficient_rows": len(coefficients),
        "trial_free_dofs": len(coefficients[0]),
        "reciprocal_majorant_order": 5,
        "quadrature_points": built["quadrature_points_used"],
        "assembly_seconds": built["assembly_seconds"],
        "bernstein_seconds": bound["bernstein_seconds"],
        "elements": built["elements_used"],
        "theta_min": str(built["theta_min"]),
        "theta_max": str(built["theta_max"]),
        "lower_polynomial_total_degree": built["maximum_total_degree"],
        "lower_polynomial_nonzero_coefficients": len(built["lower_polynomial"]),
        "energy_interval_nonzero_coefficients": built["energy_interval_coefficient_count"],
        "energy_uniform_coefficient_error_on_cube": str(
            built["energy_uniform_coefficient_error"]
        ),
        "feasible_domain": "[-1,1]^3 intersect exact volume slab -c4 <= c.y <= c4",
        "bernstein_target": str(F(args.target)),
        "bernstein_max_depth": args.max_depth,
        "bernstein_lower_bound": str(bound["lower_bound"]),
        "bernstein_target_met": bound["target_met"],
        "bernstein_leaf_count": bound["leaf_count"],
        "bernstein_pruned_box_count": bound["pruned_box_count"],
        "bernstein_max_depth_reached": bound["max_depth"],
        "lower_bound_valid": bound["lower_bound_valid"],
        "lower_bound_certified": bound["lower_bound_valid"],
        "positive_lower_bound_proved": bound["positive_lower_bound_proved"],
        "upper_bound_certified": True,
        "upper_bound_at_incumbent": str(upper["compliance_upper"]),
        "upper_bound_design_y": _fraction_strings(trial_y),
        "upper_bound_design_z": _fraction_strings(trial_z),
        "upper_bound_inverse_residual_norm": str(upper["inverse_residual_norm_upper"]),
        "upper_bound_inverse_norm": str(upper["inverse_norm_upper"]),
        "upper_bound_residual_norm_sq": str(upper["residual_norm_sq_upper"]),
        "upper_bound_residual_energy_base": str(upper["residual_energy_base_upper"]),
        "upper_bound_residual_energy_correction": str(upper["residual_energy_neumann_correction"]),
        "upper_bound_residual_energy_upper": str(upper["residual_energy_upper"]),
        "upper_bound_stiffness_interval_decimal_places": upper["stiffness_interval_decimal_places"],
        "absolute_compliance_gap": str(upper["compliance_upper"]-bound["lower_bound"]),
        "certified_relative_gap_over_lower": (
            str(relative_gap) if relative_gap is not None else None
        ),
        "compliance_bracket_valid": True,
        "compliance_bracket_certified": True,
        "bernstein_target_met": bound["bernstein_target_met"],
        "limitations": [
            "this is a lower bound from one fixed rationalized cubic trial field",
            "the floating-point comparison artifact is used only to select and freeze rational trial coefficients",
            "the feasible upper bound is evaluated at the rationalized polished incumbent", 
            "the lower bound still uses one fixed rationalized cubic trial field",
            "the four-factor slack decomposition is not yet available",
        ],
    }
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
