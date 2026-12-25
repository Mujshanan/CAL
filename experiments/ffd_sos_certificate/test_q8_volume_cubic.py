from fractions import Fraction as F

import numpy as np

from q8_volume_cubic import (
    Q8TaperedBeamFE,
    fit_cubic_trial_field,
    q8_shape,
    q8_shape_derivatives,
    total_degree_exponents,
    volume_coefficients,
    volume_nullspace_map,
)


def test_q8_shape_partition_and_derivative_partition():
    for xi, eta in [(-0.7, -0.4), (0.0, 0.0), (0.3, 0.8)]:
        assert abs(float(np.sum(q8_shape(xi, eta)))-1.0) < 1e-13
        deriv = q8_shape_derivatives(xi, eta)
        assert np.max(np.abs(np.sum(deriv, axis=1))) < 1e-13


def test_volume_nullspace_map_satisfies_equality_exactly():
    coeffs = volume_coefficients(4)
    z = volume_nullspace_map((F(1, 5), F(-1, 7), F(1, 9)), coeffs)
    assert sum((a*b for a, b in zip(coeffs, z)), F(0)) == 0
    assert all(-1 <= value <= 1 for value in z)


def test_cubic_basis_has_expected_term_count():
    assert len(total_degree_exponents(3, 3)) == 20  # m=4, d=3
    assert len(total_degree_exponents(5, 3)) == 56  # m=6, d=5
    assert len(total_degree_exponents(7, 3)) == 120  # m=8, d=7


def test_q8_model_has_positive_compliance_on_volume_surface():
    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    z = model.independent_coordinates(np.zeros(3))
    assert all(abs(float(value)) < 1e-14 for value in z)
    assert model.compliance(z) > 0


def test_cubic_trial_fit_returns_rational_coefficients():
    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    field = fit_cubic_trial_field(model, power=6, seed=20261226, decimals=8)
    assert len(field.exponents) == 20
    assert len(field.coefficients) == 20
    assert all(isinstance(value, F)
               for row in field.coefficients for value in row)
    assert field.sample_count >= len(field.exponents)
    assert np.isfinite(field.fit_relative_residual)
    assert field.fit_relative_residual >= 0


def test_model_exposes_exact_feasible_affine_slab():
    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    coefficients, lower, upper = model.feasible_affine_slab()
    assert coefficients == model.volume_coefficients[:-1]
    assert lower == -model.volume_coefficients[-1]
    assert upper == model.volume_coefficients[-1]
    assert model.feasible([0, 0, 0])
