"""Exact-interval reciprocal-majorant integration for the Q8 tapered beam.

The Q8 geometry is x=8t, y=eta*h0(t)*(1+A*sum(phi_j(t) z_j)).
Because the hat breakpoints align with element boundaries, this map is
bilinear on each element and Q8 interpolation reproduces it exactly.
Consequently det(J)=d0(t)*(1+alpha(t)^T z), with
d0=2*h0(t)/(nx*ny) and alpha_j=A*phi_j(t).

The x-Gauss coordinate sqrt(3/5) is enclosed rationally. All subsequent
hat-function, alpha, theta, and determinant bounds use Fraction intervals.
This certifies the reciprocal majorant over the full physical control box
[-1,1]^m, which is conservative relative to the volume-equality slice.

No FE solve, SOS solver, Gram matrix, or SOS gap is claimed here.
"""
from __future__ import annotations

import json
from fractions import Fraction as F

from q8_volume_cubic import Q8TaperedBeamFE
from reciprocal_majorant_verification import I, sqrt_enclosure, verify_majorant


def _hat_interval(t: I, center: F, spacing: F) -> I:
    """Outward interval for max(0, 1-|t-center|/spacing)."""
    if t.hi <= center:
        distance = I(center - t.hi, center - t.lo)
    elif t.lo >= center:
        distance = I(t.lo - center, t.hi - center)
    else:
        distance = I(0, max(center - t.lo, t.hi - center))
    lower = max(F(0), F(1) - distance.hi / spacing)
    upper = max(F(0), F(1) - distance.lo / spacing)
    return I(lower, upper)


def _x_profiles(model: Q8TaperedBeamFE):
    nx, m = model.nx, model.m
    gauss = sqrt_enclosure(F(3, 5), bits=192)
    xi_values = (-gauss, I(0), gauss)
    spacing = F(1, m + 1)
    amplitude = F(str(model.amplitude))
    h0_base, h0_slope = F(7, 5), F(3, 5)
    profiles = []
    for ex in range(nx):
        for qx, xi in enumerate(xi_values):
            t = (I(ex) + (I(1) + xi) / 2) / nx
            alpha = tuple(
                amplitude * _hat_interval(t, F(j + 1, m + 1), spacing)
                for j in range(m)
            )
            if any(a.lo < 0 for a in alpha):
                raise ArithmeticError("hat coefficient enclosure became negative")
            # The adjacent triangular hats form a partition of unity between
            # centers and have sum <= 1 on the end intervals. This exact
            # identity tightens interval dependency inflation in the sum.
            theta_upper = min(sum((a.hi for a in alpha), F(0)), amplitude)
            h0 = I(h0_base) - I(h0_slope) * t
            d0 = I(F(2, nx * model.ny)) * h0
            determinant_lower = d0.lo * (1 - theta_upper)
            if theta_upper >= 1 or determinant_lower <= 0:
                raise ArithmeticError("Q8 determinant contraction gate failed")
            profiles.append({
                "element_x": ex,
                "gauss_x": qx,
                "t_interval": t,
                "alpha_intervals": alpha,
                "theta_upper": theta_upper,
                "d0_interval": d0,
                "determinant_lower": determinant_lower,
            })
    return profiles


def run_q8_reciprocal_integration(
    m: int = 4,
    amplitude: str = "0.1",
    nx: int = 5,
    ny: int = 2,
    degree: int = 4,
    max_depth: int = 16,
):
    """Build exact Q8 geometry bounds and certify both reciprocal majorants."""
    model = Q8TaperedBeamFE(nx=nx, ny=ny, m=m, amplitude=float(amplitude))
    profiles = _x_profiles(model)
    certificates = []
    for profile in profiles:
        theta = profile["theta_upper"]
        for method in ("taylor", "chebyshev"):
            result = verify_majorant(method, theta, degree, max_depth=max_depth)
            certificates.append({
                "element_x": profile["element_x"],
                "gauss_x": profile["gauss_x"],
                "method": method,
                "theta_upper": str(theta),
                "d0_lower": str(profile["d0_interval"].lo),
                "determinant_lower": str(profile["determinant_lower"]),
                "coefficient_interval_width_max":
                    result["max_coefficient_interval_width"],
                "max_coefficient_abs_upper":
                    result["max_coefficient_abs_upper"],
                "tail_bound_interval": repr(result["tail_bound_interval"]),
                "positivity": result["positivity"],
            })
    quadrature_points = nx * ny * 9
    expected_profiles = nx * 3
    if len(profiles) != expected_profiles:
        raise AssertionError("unexpected number of unique x-quadrature profiles")
    statuses = [row["positivity"]["status"] for row in certificates]
    return {
        "model": "Q8 tapered beam",
        "m": m,
        "amplitude": amplitude,
        "mesh": [nx, ny],
        "elements": nx * ny,
        "gauss_points": quadrature_points,
        "unique_x_profiles": len(profiles),
        "reciprocal_degree": degree,
        "control_domain": "full box [-1,1]^m (conservative)",
        "max_theta_upper": str(max(p["theta_upper"] for p in profiles)),
        "min_d0_lower": str(min(p["d0_interval"].lo for p in profiles)),
        "min_determinant_lower": str(min(p["determinant_lower"] for p in profiles)),
        "certificate_counts": {
            "PASS": statuses.count("PASS"),
            "FAIL": statuses.count("FAIL"),
            "INCONCLUSIVE": statuses.count("INCONCLUSIVE"),
        },
        "certificates": certificates,
        "scope_note": (
            "Exact-rational interval geometry and scalar reciprocal positivity; "
            "not an SOS/Gram certificate or an FE compliance certificate."
        ),
    }


def main():
    report = run_q8_reciprocal_integration()
    print(json.dumps(report, indent=2))
    if report["certificate_counts"]["FAIL"]:
        raise SystemExit(1)
    if report["certificate_counts"]["INCONCLUSIVE"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
