"""Direct exact-Q8 / independent scalar reciprocal cross-check.

Every one of the 90 Q8 Gauss points is evaluated through the exact
Q(sqrt(15)) determinant-polynomial builder.  The Q8 Chebyshev polynomial is
then compared coefficient-by-coefficient with an independently constructed
scalar Chebyshev polynomial composed with that exact affine determinant ratio.
Both Taylor and Chebyshev residuals are checked over the complete certified
reciprocal interval by rational Bernstein subdivision.

This is a reciprocal-majorant verification only.  It does not construct an
SOS/Gram certificate, solve the FE compliance problem, or compare SOS gaps.
"""
from __future__ import annotations

import json
from fractions import Fraction as F

from q8_chebyshev_majorant import (
    affine_theta_bound,
    chebyshev_reciprocal_interval_polynomial,
    q15_affine_ratio,
)
from q8_energy_polynomial import quadrature_polynomial
from q8_exact_quadrature import GAUSS_POINTS, enclose_q15
from q8_volume_cubic import volume_coefficients
from reciprocal_majorant_verification import (
    I,
    reciprocal_polynomial,
    verify_majorant,
)


def _poly_add(left, right):
    out = dict(left)
    for exponent, coefficient in right.items():
        out[exponent] = out.get(exponent, I(0)) + coefficient
    return {
        exponent: coefficient
        for exponent, coefficient in out.items()
        if coefficient.lo != 0 or coefficient.hi != 0
    }


def _poly_scale(poly, scalar):
    return {
        exponent: coefficient * scalar
        for exponent, coefficient in poly.items()
        if coefficient.lo != 0 or coefficient.hi != 0
    }


def _poly_mul(left, right):
    out = {}
    for left_exp, left_coefficient in left.items():
        for right_exp, right_coefficient in right.items():
            exponent = tuple(a + b for a, b in zip(left_exp, right_exp))
            out[exponent] = (
                out.get(exponent, I(0)) + left_coefficient * right_coefficient
            )
    return {
        exponent: coefficient
        for exponent, coefficient in out.items()
        if coefficient.lo != 0 or coefficient.hi != 0
    }


def _compose_scalar_polynomial(coefficients, t_poly, dimension, decimal_places=30):
    """Compose interval scalar coefficients P(r) with exact Q15 t(y)."""
    t_interval = {
        exponent: I(*enclose_q15(coefficient, decimal_places))
        for exponent, coefficient in t_poly.items()
    }
    zero = (0,) * dimension
    result = {}
    power = {zero: I(1)}
    for coefficient in coefficients:
        result = _poly_add(result, _poly_scale(power, coefficient))
        power = _poly_mul(power, t_interval)
    return result


def _coefficient_intersection_report(left, right, dimension):
    """Check that two independent interval constructions overlap per monomial."""
    zero = (0,) * dimension
    exponents = set(left) | set(right)
    disjoint = []
    maximum_intersection_width = F(0)
    for exponent in exponents:
        a = left.get(exponent, (F(0), F(0)))
        b = right.get(exponent, I(0))
        if not isinstance(a, I):
            a = I(*a)
        lower = max(a.lo, b.lo)
        upper = min(a.hi, b.hi)
        if lower > upper:
            disjoint.append({
                "exponent": list(exponent),
                "q8_interval": [str(a.lo), str(a.hi)],
                "scalar_composition_interval": [str(b.lo), str(b.hi)],
            })
        else:
            maximum_intersection_width = max(
                maximum_intersection_width, upper - lower
            )
    if zero not in exponents:
        raise AssertionError("constant coefficient missing from reciprocal polynomial")
    return {
        "overlap": not disjoint,
        "monomial_count": len(exponents),
        "disjoint_coefficients": disjoint,
        "max_intersection_width": str(maximum_intersection_width),
    }


def run_q8_reciprocal_integration(
    m=4,
    amplitude="0.1",
    nx=5,
    ny=2,
    degree=4,
    max_depth=16,
    decimal_places=30,
):
    """Run direct exact-Q8 cross-checks at all 90 quadrature points."""
    if nx % (m + 1):
        raise ValueError("nx must align with the FFD hat breakpoints (m+1)")
    if degree < 0 or max_depth < 0:
        raise ValueError("degree and max_depth must be nonnegative")

    amplitude_q = F(amplitude)
    dimension = m - 1
    volume = volume_coefficients(m)
    slab = (volume[:-1], -volume[-1], volume[-1])
    point_records = []
    profile_determinants = {}
    statuses = {"taylor": [], "chebyshev": []}
    q8_overlap_count = 0
    minimum_d0 = None
    minimum_det = None
    maximum_theta = F(0)

    for element_x in range(nx):
        for element_y in range(ny):
            for qx, xi in enumerate(GAUSS_POINTS):
                for qy, eta in enumerate(GAUSS_POINTS):
                    det_poly, _cofactor, _unused = quadrature_polynomial(
                        nx,
                        ny,
                        m,
                        amplitude_q,
                        element_x,
                        element_y,
                        xi,
                        eta,
                        build_numerator=False,
                    )
                    t_poly, det0 = q15_affine_ratio(det_poly)
                    if any(len(exponent) != dimension for exponent in t_poly):
                        raise AssertionError("Q8 determinant ratio has wrong dimension")
                    theta = affine_theta_bound(
                        t_poly, decimal_places=24, slab=slab
                    )
                    d0_lo, d0_hi = enclose_q15(det0, decimal_places)
                    determinant_lower = d0_lo * (1 - theta)
                    if d0_lo <= 0 or determinant_lower <= 0:
                        raise ArithmeticError("Q8 determinant lower bound is not positive")

                    profile_key = (element_x, qx)
                    previous = profile_determinants.get(profile_key)
                    profile_value = (dict(t_poly), det0, theta)
                    if previous is None:
                        profile_determinants[profile_key] = profile_value
                    elif previous != profile_value:
                        raise AssertionError(
                            "exact determinant unexpectedly depends on element-y or eta"
                        )

                    q8_poly, q8_tail_upper = (
                        chebyshev_reciprocal_interval_polynomial(
                            t_poly,
                            theta,
                            order=degree + 1,
                            decimal_places=decimal_places,
                            dimension=dimension,
                        )
                    )
                    scalar_cheb = verify_majorant(
                        "chebyshev", theta, degree, max_depth=max_depth
                    )
                    scalar_taylor = verify_majorant(
                        "taylor", theta, degree, max_depth=max_depth
                    )
                    composed_scalar = _compose_scalar_polynomial(
                        scalar_cheb["coefficients"],
                        t_poly,
                        dimension,
                        decimal_places=decimal_places,
                    )
                    overlap = _coefficient_intersection_report(
                        q8_poly, composed_scalar, dimension
                    )
                    if not overlap["overlap"]:
                        raise AssertionError(
                            "Q8 Chebyshev coefficients disagree with independent "
                            "scalar polynomial composition"
                        )
                    q8_overlap_count += 1
                    statuses["chebyshev"].append(
                        scalar_cheb["positivity"]["status"]
                    )
                    statuses["taylor"].append(
                        scalar_taylor["positivity"]["status"]
                    )
                    if scalar_cheb["positivity"]["status"] != "PASS":
                        pass
                    if scalar_taylor["positivity"]["status"] != "PASS":
                        pass

                    maximum_theta = max(maximum_theta, theta)
                    minimum_d0 = d0_lo if minimum_d0 is None else min(minimum_d0, d0_lo)
                    minimum_det = (
                        determinant_lower
                        if minimum_det is None
                        else min(minimum_det, determinant_lower)
                    )
                    point_records.append({
                        "element": [element_x, element_y],
                        "gauss_index": [qx, qy],
                        "theta_upper": str(theta),
                        "det0_interval": [str(d0_lo), str(d0_hi)],
                        "determinant_lower": str(determinant_lower),
                        "q8_chebyshev_order": degree + 1,
                        "scalar_chebyshev_degree": degree,
                        "q8_scalar_coefficient_crosscheck": overlap,
                        "q8_tail_upper": str(q8_tail_upper),
                        "chebyshev": {
                            "status": scalar_cheb["positivity"]["status"],
                            "subdivision_depth": scalar_cheb["positivity"].get(
                                "subdivision_depth"
                            ),
                            "tail_bound_interval": repr(
                                scalar_cheb["tail_bound_interval"]
                            ),
                            "max_coefficient_interval_width":
                                scalar_cheb["max_coefficient_interval_width"],
                        },
                        "taylor": {
                            "status": scalar_taylor["positivity"]["status"],
                            "subdivision_depth": scalar_taylor["positivity"].get(
                                "subdivision_depth"
                            ),
                            "tail_bound_interval": repr(
                                scalar_taylor["tail_bound_interval"]
                            ),
                            "max_coefficient_interval_width":
                                scalar_taylor["max_coefficient_interval_width"],
                        },
                    })

    point_count = nx * ny * 9
    if len(point_records) != point_count:
        raise AssertionError("not all Q8 Gauss points were processed")
    if q8_overlap_count != point_count:
        raise AssertionError("not all Q8 Chebyshev polynomials were cross-checked")
    counts = {
        method: {
            "PASS": values.count("PASS"),
            "FAIL": values.count("FAIL"),
            "INCONCLUSIVE": values.count("INCONCLUSIVE"),
        }
        for method, values in statuses.items()
    }
    return {
        "model": "exact Q8 tapered beam determinant",
        "m": m,
        "amplitude": str(amplitude_q),
        "mesh": [nx, ny],
        "elements": nx * ny,
        "gauss_points": point_count,
        "unique_exact_determinant_profiles": len(profile_determinants),
        "control_domain": "volume-equality feasible slab intersected with [-1,1]^(m-1)",
        "q8_chebyshev_order": degree + 1,
        "independent_scalar_chebyshev_degree": degree,
        "max_certified_theta": str(maximum_theta),
        "min_reference_determinant_lower": str(minimum_d0),
        "min_jacobian_determinant_lower": str(minimum_det),
        "q8_scalar_coefficient_crosschecks": q8_overlap_count,
        "positivity_counts": counts,
        "all_positive_certificates_pass": all(
            counts[method]["PASS"] == point_count
            and counts[method]["FAIL"] == 0
            and counts[method]["INCONCLUSIVE"] == 0
            for method in counts
        ),
        "points": point_records,
        "scope_note": (
            "Direct exact-Q8 determinant-polynomial and reciprocal-majorant "
            "verification only; no SOS/Gram or FE compliance certificate."
        ),
    }


def main():
    report = run_q8_reciprocal_integration()
    print(json.dumps(report, indent=2))
    if not report["all_positive_certificates_pass"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
