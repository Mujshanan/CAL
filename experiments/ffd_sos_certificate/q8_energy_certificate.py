"""Assemble a Q8 cubic-field compliance lower polynomial (m=4 first).

Uses exact Q(sqrt(15)) geometry/numerators, rationalized trial coefficients,
rational interval Chebyshev majorants, and exact slab Bernstein subdivision.
Returns a lower bound only; no feasible compliance upper bound is inferred.
"""
from fractions import Fraction as F
from time import perf_counter

from q8_exact_quadrature import GAUSS_POINTS, GAUSS_WEIGHTS
from q8_volume_cubic import Q8TaperedBeamFE
from q8_energy_polynomial import contract_cofactor_with_trial_field, quadrature_polynomial
from q8_chebyshev_majorant import (
    affine_theta_bound, chebyshev_reciprocal_interval_polynomial,
    polynomial_interval_product, det0_inverse_interval,
    coefficient_midpoint_and_error, q15_affine_ratio, _pscale, _padd,
)
from bernstein_bounds import subdivided_bernstein_slab_bound


def _rational_trial_field(exponents, coefficients):
    exponents = tuple(tuple(int(k) for k in alpha) for alpha in exponents)
    coefficients = tuple(tuple(F(value) for value in row) for row in coefficients)
    if not exponents or len(exponents) != len(coefficients):
        raise ValueError("invalid trial field dimensions")
    if any(len(alpha) != len(exponents[0]) for alpha in exponents):
        raise ValueError("inconsistent exponent dimensions")
    nfree = len(coefficients[0])
    if any(len(row) != nfree for row in coefficients):
        raise ValueError("inconsistent coefficient row dimensions")
    return exponents, coefficients, nfree


def build_q8_energy_lower_polynomial(
        trial_exponents, trial_coefficients, nx=5, ny=2, m=4,
        amplitude=F(3, 10), reciprocal_order=5,
        geometry_precision=24, majorant_precision=30,
        element_limit=None):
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
    energy_interval = {}
    theta_values = []
    point_count = 0
    elements_used = len(model.elements) if element_limit is None else element_limit
    for element_index, nodes in enumerate(model.elements[:elements_used]):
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
        print(f"Q8 assembly progress: element={element_index + 1}/{elements_used} "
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
        "elements_used": elements_used,
        "global_complete_assembly": element_limit is None,
        "theta_min": min(theta_values) if theta_values else F(0),
        "theta_max": max(theta_values) if theta_values else F(0),
        "maximum_total_degree": max(map(sum, lower), default=0),
        "model": model,
    }


def certify_q8_slab_lower_bound(build_result, target=F(0), max_depth=8):
    """Run exact Bernstein subdivision on the original volume-equality slab."""
    if not build_result["global_complete_assembly"]:
        raise ValueError("partial element assembly cannot be a global certificate")
    model = build_result["model"]
    coefficients, lower, upper = model.feasible_affine_slab()
    bernstein_started = perf_counter()
    result = subdivided_bernstein_slab_bound(
        build_result["lower_polynomial"], [(-1, 1)]*(model.m-1),
        coefficients, lower, upper, target=target, max_depth=max_depth,
    )
    bernstein_seconds = perf_counter() - bernstein_started
    return {
        "bernstein_seconds": bernstein_seconds,
        "lower_bound": result.lower_bound,
        "target_met": result.certified,
        "leaf_count": len(result.leaves),
        "pruned_box_count": result.pruned_boxes,
        "max_depth": max((leaf.depth for leaf in result.leaves), default=0),
        "certified": True,
    }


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
    args = parser.parse_args()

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
        element_limit=None,
    )
    if not built["global_complete_assembly"] or built["quadrature_points_used"] != 90:
        raise ArithmeticError("full Q8 assembly must contain all 10x9 quadrature points")
    bound = certify_q8_slab_lower_bound(
        built, target=F(args.target), max_depth=args.max_depth
    )
    report = {
        "status": "GLOBAL_Q8_COMPLIANCE_LOWER_BOUND_ONLY_NO_UPPER_CERTIFICATE",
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
        "lower_bound_certified": bound["certified"],
        "upper_bound": None,
        "certified_compliance_gap": None,
        "limitations": [
            "this is a lower bound from one fixed rationalized cubic trial field",
            "the floating-point comparison artifact is used only to select and freeze rational trial coefficients",
            "no interval-certified feasible compliance upper bound has been constructed",
            "no total compliance gap or four-factor slack decomposition is claimed",
        ],
    }
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
