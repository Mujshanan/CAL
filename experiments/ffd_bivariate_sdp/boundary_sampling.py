"""Exact Bernstein-boundary determinant-image sampling.

The family consists of separable biquadratic maps F(x,y)=(a(x),b(y)).
Their Jacobian determinants are products of positive affine factors, so the
degree-(3,3) Bernstein coefficients are nonnegative by construction. Rational
endpoint slopes let the sampler place the minimum coefficient arbitrarily
close to zero while retaining an exact 3x3 control-net witness.
"""
from __future__ import annotations

import random
from fractions import Fraction

from experiments.ffd_bivariate_sdp.exact_verifier import (
    bernstein_sign_check,
    determinant_polynomial,
    poly_evaluate,
)

Q = Fraction
GRID_1D = (Q(0), Q(1, 2), Q(1))
GRID = tuple((x, y) for x in GRID_1D for y in GRID_1D)
LOW_SLOPES = (Q(1, 100), Q(1, 200))
HIGH_SLOPES = (Q(1, 2), Q(1), Q(2))
DEFAULT_BERNSTEIN_EPSILON = Q(1, 10_000)


def _coordinate_controls(left_slope: Q, right_slope: Q) -> tuple[Q, Q, Q]:
    """Quadratic Bezier controls whose derivative is left*(1-t)+right*t."""
    return Q(0), Q(left_slope, 2), (Q(left_slope) + Q(right_slope)) / 2


def boundary_control_net(
    x_slopes: tuple[Q, Q], y_slopes: tuple[Q, Q]
) -> tuple[tuple[tuple[Q, Q], ...], ...]:
    """Build P_ij for F(x,y)=(a(x),b(y)) with positive affine derivatives."""
    ax = _coordinate_controls(*x_slopes)
    by = _coordinate_controls(*y_slopes)
    return tuple(tuple((ax[i], by[j]) for j in range(3)) for i in range(3))


def generate_boundary_bernstein_samples(
    *,
    seed_base: int = 20_261_226,
    sample_count: int = 8,
    epsilon: Q = DEFAULT_BERNSTEIN_EPSILON,
) -> list[dict[str, object]]:
    """Generate exact rational nets with 0 < min(b_ij) <= epsilon."""
    if sample_count <= 0 or epsilon <= 0:
        raise ValueError("sample_count and epsilon must be positive")
    samples = []
    seen = set()
    for index in range(sample_count):
        attempt = 0
        while True:
            seed = seed_base + index * 1000 + attempt
            rng = random.Random(seed)
            x_low = rng.choice(LOW_SLOPES)
            y_low = rng.choice(LOW_SLOPES)
            x_high = rng.choice(HIGH_SLOPES)
            y_high = rng.choice(HIGH_SLOPES)
            x_slopes = (x_low, x_high) if rng.randrange(2) == 0 else (x_high, x_low)
            y_slopes = (y_low, y_high) if rng.randrange(2) == 0 else (y_high, y_low)
            net = boundary_control_net(x_slopes, y_slopes)
            signature = tuple(
                coordinate for row in net for point in row for coordinate in point
            )
            if signature not in seen:
                seen.add(signature)
                break
            attempt += 1
            if attempt > 100:
                raise RuntimeError("could not draw a distinct boundary sample")
        polynomial = determinant_polynomial(net)
        bernstein = bernstein_sign_check(polynomial)
        minimum = bernstein["min_coefficient"]
        if not (Q(0) < minimum <= epsilon):
            raise ArithmeticError(
                f"constructed sample {index} missed boundary band: {minimum}"
            )
        grid_values = tuple(poly_evaluate(polynomial, x, y) for x, y in GRID)
        samples.append({
            "net": net,
            "determinant": polynomial,
            "bernstein_coefficients": bernstein["coefficients"],
            "bernstein_min": minimum,
            "bernstein_max": max(bernstein["coefficients"]),
            "grid_det_values": grid_values,
            "grid_det_min": min(grid_values),
            "provenance": {
                "regime": "boundary_bernstein_nonnegative",
                "family": "separable_biquadratic_map_F=(a(x),b(y))",
                "rng_type": "random.Random (Mersenne Twister)",
                "seed": seed,
                "distribution": (
                    "independent rational endpoint slopes: low in "
                    "{1/100,1/200}, high in {1/2,1,2}; endpoint order randomized"
                ),
                "x_derivative_endpoint_slopes": [str(v) for v in x_slopes],
                "y_derivative_endpoint_slopes": [str(v) for v in y_slopes],
                "bernstein_epsilon": str(epsilon),
                "bernstein_min_exact": str(minimum),
                "denominator_bound": max(
                    coordinate.denominator
                    for row in net for point in row for coordinate in point
                ),
                "grid": [str(v) for v in GRID_1D],
                "grid_det_filter": "diagnostic only; acceptance is exact Bernstein sign",
            },
        })
    return samples
