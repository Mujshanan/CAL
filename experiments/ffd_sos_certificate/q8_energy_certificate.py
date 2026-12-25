"""Assemble a Q8 cubic-field compliance lower polynomial (m=4 first).

Uses exact Q(sqrt(15)) geometry/numerators, rationalized trial coefficients,
rational interval Chebyshev majorants, and exact slab Bernstein subdivision.
Returns a lower bound only; no feasible compliance upper bound is inferred.
"""
from fractions import Fraction as F

from q8_exact_quadrature import GAUSS_POINTS, GAUSS_WEIGHTS
from q8_volume_cubic import Q8TaperedBeamFE
from q8_energy_polynomial import contract_numerator_with_trial_field, quadrature_polynomial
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
                det, _W, N = quadrature_polynomial(
                    nx, ny, m, amplitude, ex, ey, xi, eta
                )
                t_poly, det0 = q15_affine_ratio(det)
                theta = affine_theta_bound(t_poly, geometry_precision)
                p_interval, _tail_upper = chebyshev_reciprocal_interval_polynomial(
                    t_poly, theta, reciprocal_order, majorant_precision
                )
                numerator = contract_numerator_with_trial_field(
                    N, exponents, coefficients, local_free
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
    result = subdivided_bernstein_slab_bound(
        build_result["lower_polynomial"], [(-1, 1)]*(model.m-1),
        coefficients, lower, upper, target=target, max_depth=max_depth,
    )
    return {
        "lower_bound": result.lower_bound,
        "target_met": result.certified,
        "leaf_count": len(result.leaves),
        "pruned_box_count": result.pruned_boxes,
        "max_depth": max((leaf.depth for leaf in result.leaves), default=0),
        "certified": True,
    }
