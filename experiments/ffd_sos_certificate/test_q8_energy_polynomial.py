from fractions import Fraction as F

from q8_exact_quadrature import GAUSS_POINTS, Q15
from q8_energy_polynomial import (
    quadrature_polynomial, interval_width_report, matrix_numerator_width_report,
)
from q8_volume_cubic import Q8TaperedBeamFE


def test_m4_q8_quadrature_determinant_and_energy_numerator_degrees():
    nx, ny, m = 5, 2, 4
    model = Q8TaperedBeamFE(nx=nx, ny=ny, m=m, amplitude=0.30)
    for ex, ey in ((0, 0), (1, 1), (3, 0), (4, 1)):
        for xi in GAUSS_POINTS:
            for eta in GAUSS_POINTS:
                det, W, N = quadrature_polynomial(
                    nx, ny, m, F(3, 10), ex, ey, xi, eta
                )
                assert all(sum(alpha) <= 1 for alpha in det)
                assert all(sum(alpha) <= 1 for row in W for p in row
                           for alpha in p)
                assert all(sum(alpha) <= 2 for row in N for p in row
                           for alpha in p)
                assert all(
                    N[i][j] == N[j][i]
                    for i in range(16) for j in range(16)
                )


def test_m4_q8_numerator_interval_width_is_finite_and_collective():
    det, _W, N = quadrature_polynomial(
        5, 2, 4, F(3, 10), 2, 1, GAUSS_POINTS[0], GAUSS_POINTS[2]
    )
    d = interval_width_report(det, 24)
    n = matrix_numerator_width_report(N, 24)
    assert d["coefficient_count"] > 0
    assert n["coefficient_count"] > 0
    assert d["max_coefficient_radius"] >= 0
    assert n["max_coefficient_radius"] >= 0
    assert n["sum_coefficient_radii"] >= n["max_coefficient_radius"]


def test_q8_energy_numerator_polynomial_matches_exact_point_evaluation():
    nx, ny, m = 5, 2, 4
    y = (F(1, 10), F(-1, 5), F(3, 20))
    model = Q8TaperedBeamFE(nx=nx, ny=ny, m=m, amplitude=0.30)
    z = model.independent_coordinates(y)
    ex, ey, xi, eta = 3, 1, GAUSS_POINTS[1], GAUSS_POINTS[2]
    det_poly, W_poly, _N = quadrature_polynomial(
        nx, ny, m, F(3, 10), ex, ey, xi, eta
    )
    # Evaluate sparse Q(sqrt(15)) polynomials at exact rational y.
    def evaluate(poly):
        out = Q15()
        for alpha, coefficient in poly.items():
            monomial = F(1)
            for value, power in zip(y, alpha):
                monomial *= value**power
            out += coefficient*monomial
        return out

    from q8_exact_quadrature import element_quadrature_data
    exact = list(element_quadrature_data(
        nx, ny, m, F(3, 10), z, ex, ey
    ))
    item = next(item for item in exact if item[3] == (xi, eta))
    B_exact, det_exact, _weight, _point = item
    assert (evaluate(det_poly)-det_exact).sign() == 0
    for r in range(3):
        for c in range(16):
            # W = det(J) B, with exact algebraic entries.
            assert (evaluate(W_poly[r][c]) - det_exact*B_exact[r][c]).sign() == 0
