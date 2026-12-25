from fractions import Fraction as F

import numpy as np

from q8_exact_quadrature import (
    GAUSS_POINTS,
    GAUSS_WEIGHTS,
    Q15,
    element_quadrature_data,
    enclose_element_stiffness,
    enclose_q15,
    exact_element_stiffness,
    sqrt15_bounds,
)
from q8_volume_cubic import (
    D,
    GAUSS_3,
    GAUSS_W3,
    Q8TaperedBeamFE,
    q8_shape_derivatives,
)


def test_q15_field_arithmetic_is_exact():
    x = Q15(F(2, 3), F(1, 5))
    y = Q15(F(7, 4), F(-2, 9))
    product = x*y
    assert product.a == F(2, 3)*F(7, 4) + 15*F(1, 5)*F(-2, 9)
    assert product.b == F(2, 3)*F(-2, 9) + F(1, 5)*F(7, 4)
    assert x/x == Q15(F(1), F(0))
    assert Q15(F(1), F(-1, 10)).sign() == 1
    assert Q15(F(1), F(-1)).sign() == -1
    assert Q15(F(-1), F(1)).sign() == 1
    assert Q15(F(-1), F(1, 10)).sign() == -1
    assert tuple(float(v) for v in GAUSS_POINTS) == tuple(GAUSS_3)
    assert tuple(float(v) for v in GAUSS_WEIGHTS) == tuple(GAUSS_W3)


def test_exact_q8_quadrature_matches_float_kinematics():
    model = Q8TaperedBeamFE(nx=5, ny=2, m=4, amplitude=0.30)
    y = (F(1, 10), F(-1, 5), F(3, 20))
    z = model.independent_coordinates(y)
    exact_z = tuple(v if isinstance(v, F) else F(v) for v in z)
    coordinates = model.coordinates([float(v) for v in exact_z])

    for ex, ey in ((0, 0), (2, 1), (4, 1)):
        nodes = model.elements[ex*model.ny+ey]
        xe = coordinates[list(nodes)]
        exact_data = list(element_quadrature_data(
            model.nx, model.ny, model.m, F(3, 10), exact_z, ex, ey
        ))
        assert len(exact_data) == 9
        for (B_exact, det_exact, weight_exact, point), xi, wx in zip(
                exact_data, GAUSS_3, GAUSS_W3):
            qx = GAUSS_POINTS.index(point[0])
            qy = GAUSS_POINTS.index(point[1])
            eta = float(point[1])
            dN = q8_shape_derivatives(float(point[0]), eta)
            J = dN @ xe
            det_float = np.linalg.det(J)
            grad = np.linalg.solve(J, dN)
            B_float = np.zeros((3, 16))
            for node in range(8):
                B_float[0, 2*node] = grad[0, node]
                B_float[1, 2*node+1] = grad[1, node]
                B_float[2, 2*node] = grad[1, node]
                B_float[2, 2*node+1] = grad[0, node]
            B_numeric = np.array([[float(v) for v in row] for row in B_exact])
            assert abs(float(det_exact)-det_float) < 3e-11
            assert np.max(np.abs(B_numeric-B_float)) < 3e-10
            assert abs(float(weight_exact) - GAUSS_W3[qx]*GAUSS_W3[qy]) < 1e-15


def test_exact_q8_element_stiffness_matches_float_quadrature():
    model = Q8TaperedBeamFE(nx=5, ny=2, m=4, amplitude=0.30)
    z = tuple(F(0) for _ in range(4))
    exact = exact_element_stiffness(5, 2, 4, F(3, 10), z, 1, 0)
    exact_float = np.array([[float(v) for v in row] for row in exact])

    nodes = model.elements[1*model.ny]
    xe = model.coordinates([0.0]*4)[list(nodes)]
    expected = np.zeros((16, 16))
    for xi, wx in zip(GAUSS_3, GAUSS_W3):
        for eta, wy in zip(GAUSS_3, GAUSS_W3):
            dN = q8_shape_derivatives(xi, eta)
            J = dN @ xe
            grad = np.linalg.solve(J, dN)
            B = np.zeros((3, 16))
            for node in range(8):
                B[0, 2*node] = grad[0, node]
                B[1, 2*node+1] = grad[1, node]
                B[2, 2*node] = grad[1, node]
                B[2, 2*node+1] = grad[0, node]
            expected += B.T @ D @ B * np.linalg.det(J) * wx * wy
    assert np.max(np.abs(exact_float-expected)) < 5e-10
    assert np.max(np.abs(exact_float-exact_float.T)) < 1e-12
    assert np.all(np.diag(exact_float) > 0)



def test_rational_sqrt15_enclosures_are_exact_and_contain_algebraic_values():
    lower_root, upper_root = sqrt15_bounds(24)
    assert lower_root*lower_root < 15 < upper_root*upper_root
    for value in (
        Q15(F(1, 3), F(2, 7)),
        Q15(F(-5, 9), F(-3, 11)),
        Q15(F(7, 13), F(0)),
    ):
        lo, hi = enclose_q15(value, 24)
        assert (value-Q15(lo)).sign() >= 0
        assert (Q15(hi)-value).sign() >= 0
        assert lo <= hi


def test_exact_element_stiffness_interval_enclosure_contains_exact_matrix():
    z = tuple(F(0) for _ in range(4))
    exact = exact_element_stiffness(5, 2, 4, F(3, 10), z, 1, 0)
    enclosed = enclose_element_stiffness(
        5, 2, 4, F(3, 10), z, 1, 0, decimal_places=20
    )
    for i in range(16):
        for j in range(16):
            lo, hi = enclosed[i][j]
            assert (exact[i][j]-Q15(lo)).sign() >= 0
            assert (Q15(hi)-exact[i][j]).sign() >= 0
