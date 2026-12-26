from fractions import Fraction as F

from q8_exact_quadrature import Q15
from q8_chebyshev_majorant import (
    affine_theta_bound, chebyshev_reciprocal_interval_polynomial,
    coefficient_midpoint_and_error, q15_affine_ratio, sqrt_interval,
)


def _evaluate(poly, y):
    return sum((c*F(1) * __import__("functools").reduce(
        lambda v, pair: v*pair[1]**pair[0], zip(alpha, y), F(1)
    ) for alpha, c in poly.items()), F(0))


def test_rational_sqrt_enclosure():
    lo, hi = sqrt_interval(F(3, 7), 20)
    assert lo*lo <= F(3, 7) <= hi*hi


def test_q15_affine_determinant_ratio_is_exact():
    det0 = Q15(F(3, 2), F(1, 10))
    det_poly = {(0, 0): det0, (1, 0): Q15(F(1, 10)),
                (0, 1): Q15(F(-1, 20))}
    t, reference = q15_affine_ratio(det_poly)
    assert reference == det0
    assert t[(1, 0)] == Q15(F(1, 10))/det0
    assert t[(0, 1)] == Q15(F(-1, 20))/det0


def test_chebyshev_majorant_interval_encloses_reciprocal_on_cube():
    t = {(0, 0): Q15(), (1, 0): Q15(F(1, 4)),
         (0, 1): Q15(F(-1, 8))}
    theta = affine_theta_bound(t)
    assert theta == F(3, 8)
    p_interval, _tail = chebyshev_reciprocal_interval_polynomial(
        t, theta, order=5, decimal_places=30
    )
    midpoint, error = coefficient_midpoint_and_error(p_interval)
    # The coefficient L1 radius is a uniform enclosure on [-1,1]^2.
    for x in (F(-1), F(-1, 2), F(0), F(1, 3), F(1)):
        for y in (F(-1), F(-1, 4), F(0), F(2, 3), F(1)):
            tv = x/F(4)-y/F(8)
            majorant = _evaluate(midpoint, (x, y)) + error
            assert majorant >= 1/(1+tv)



def test_affine_theta_uses_exact_feasible_slab_vertices():
    # The cube L1 bound is 1.2, but the slab |x+y|<=1/2 removes
    # the high-|t| corners; the clipped-polytope maximum is exactly 0.3.
    t = {(0, 0): Q15(), (1, 0): Q15(F(3, 5)),
         (0, 1): Q15(F(3, 5))}
    try:
        affine_theta_bound(t)
    except ValueError:
        pass
    else:
        raise AssertionError("unclipped cube bound should fail")
    theta = affine_theta_bound(t, slab=((F(1), F(1)), F(-1, 2), F(1, 2)))
    assert theta == F(3, 10)

def test_all_90_exact_q8_points_crosscheck_and_certify():
    from q8_reciprocal_integration import run_q8_reciprocal_integration

    report = run_q8_reciprocal_integration(
        m=4, amplitude="0.1", nx=5, ny=2, degree=4, max_depth=16
    )
    assert report["gauss_points"] == 90
    assert report["unique_exact_determinant_profiles"] == 15
    assert report["q8_scalar_coefficient_crosschecks"] == 90
    assert report["all_positive_certificates_pass"]
    for method in ("taylor", "chebyshev"):
        assert report["positivity_counts"][method] == {
            "PASS": 90, "FAIL": 0, "INCONCLUSIVE": 0
        }


def test_q8_zero_variation_majorant_requires_explicit_dimension():
    import pytest

    with pytest.raises(ValueError):
        chebyshev_reciprocal_interval_polynomial({}, F(0), order=5)
    polynomial, tail = chebyshev_reciprocal_interval_polynomial(
        {}, F(0), order=5, dimension=3
    )
    assert polynomial == {(0, 0, 0): (F(1), F(1))}
    assert tail == 0
