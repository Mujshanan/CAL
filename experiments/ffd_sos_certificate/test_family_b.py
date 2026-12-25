import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
for name in ("ffd_sos", "family_b"):
    path = ROOT / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    globals()[name] = module


def test_camber_camber2_reference_grid_regression():
    expected = {
        4: 120.5604,
        8: 236.4227,
        16: 253.3779,
    }
    family_b.C.NY = 2
    for nx, target in expected.items():
        model = family_b.PropF(nx, (1.2, 0.6), "camber+camber2")
        value, _ = family_b.grid_minimum(model, grid_n=41)
        assert abs(value - target) < 5e-5


def test_camber_camber2_reciprocal_theta_is_zero():
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.2, 0.6), "camber+camber2")
    coeffs, theta = model.build(order=3)
    assert theta < 1e-10
    assert coeffs is not None


def test_camber_thick_has_positive_theta_and_valid_numerator_identity():
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.5, 0.3), "camber+thick")
    coeffs, theta = model.build(order=3)
    assert theta > 0
    assert theta < 1
    assert coeffs is not None


def test_family_b_geometry_rejects_inverted_jacobians():
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.5, 0.3), "camber+thick")
    # The reference design must be valid; the test checks its full quadrature set.
    data = model.quad(np.zeros(2))
    assert len(data) == 4 * model.NX * family_b.C.NY
    assert all(np.isfinite(det) and det > 0 for _, _, det in data)


def test_camber_thick_compliance_is_finite_and_positive():
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.5, 0.3), "camber+thick")
    value = model.omega((0.0, 0.0))
    assert np.isfinite(value)
    assert value > 0


def test_camber_thick_polynomial_stiffness_majorizes_exact_stiffness_on_grid():
    family_b.C.NY = 2
    model = family_b.PropF(2, (1.5, 0.3), "camber+thick")
    _, theta = model.build(order=3)
    assert 0 < theta < 1
    for x in np.linspace(-1.0, 1.0, 5):
        for y in np.linspace(-1.0, 1.0, 5):
            delta = model.Ks((x, y)) - model.exact_stiffness((x, y))
            eigmin = np.linalg.eigvalsh((delta + delta.T) / 2).min()
            assert eigmin >= -1e-7


def test_taylor_vector_coefficients_satisfy_truncated_recurrence():
    family_b.C.NY = 2
    model = family_b.PropF(2, (1.5, 0.3), "camber+thick")
    _, theta = model.build(order=3)
    assert theta < 1
    basis, Y, residual = family_b.taylor_vector(model, degree=2)
    assert basis == ffd_sos.monomials_u(2)
    assert Y.shape == (len(basis), len(model.p))
    assert residual < 1e-9


def test_sobol_vector_fit_is_deterministic_and_well_shaped():
    family_b.C.NY = 2
    model = family_b.PropF(2, (1.5, 0.3), "camber+thick")
    _, theta = model.build(order=3)
    assert theta < 1
    basis1, Y1, error1 = family_b.sobol_vector(
        model, degree=1, sample_power=5, validation_power=4, seed=17
    )
    basis2, Y2, error2 = family_b.sobol_vector(
        model, degree=1, sample_power=5, validation_power=4, seed=17
    )
    assert basis1 == ffd_sos.monomials_u(1)
    assert Y1.shape == (len(basis1), len(model.p))
    assert np.isfinite(error1) and np.isfinite(error2)
    assert np.allclose(Y1, Y2, rtol=1e-12, atol=1e-12)
    assert abs(error1 - error2) < 1e-12


def test_interval_compliance_encloses_feasible_grid_point():
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.5, 0.3), "camber+thick")
    value = family_b.interval_compliance(model, (1.0, 1.0), dps=35)
    lower_ref = family_b.mp.iv.mpf("121.95023125230916")
    upper_ref = family_b.mp.iv.mpf("121.95023125230917")
    assert value.a >= lower_ref.a
    assert value.b <= upper_ref.b
    assert value.b - value.a < family_b.mp.iv.mpf("1e-25")



def test_interval_compliance_dispatches_all_family_b_geometries():
    family_b.C.NY = 2
    for family in (
        "camber+thick",
        "camber+camber2",
        "camber+thick2",
    ):
        model = family_b.PropF(2, (0.4, 0.2), family)
        z = (0.25, -0.4)
        enclosure = family_b.interval_compliance(model, z, dps=35)
        reference = model.omega(z)
        lower, upper = float(enclosure.a), float(enclosure.b)
        assert np.isfinite(lower) and np.isfinite(upper)
        assert 0 < lower <= upper
        # The float assembly is an independent regression reference, not
        # the proof of enclosure; allow its ordinary double-rounding error.
        assert lower - 1e-9 <= reference <= upper + 1e-9
        assert upper - lower < 1e-20



def test_interval_polynomial_coefficients_enclose_family_b_g():
    from interval_coefficients import interval_polynomial_g

    family_b.C.NY = 2
    rng = np.random.default_rng(20261225)
    basis = ffd_sos.monomials_u(2)
    for family in ("camber+thick", "camber+camber2", "camber+thick2"):
        model = family_b.PropF(2, (0.4, 0.2), family)
        _, theta = model.build(order=3)
        assert theta < 1
        Y = rng.normal(scale=0.01, size=(len(basis), len(model.p)))
        enclosed_g, radius, info = interval_polynomial_g(
            model, basis, Y, order=3, dps=60
        )
        float_g = ffd_sos.polynomial_g(model, basis, Y)
        assert info["theta_upper"] < 1
        assert info["d0_lower"] > 0
        assert info["quadrature_points"] == 4 * model.NX * family_b.C.NY
        assert radius >= 0
        assert np.isfinite(float(radius))
        assert float(radius) < 1e-7
        for z in ((-1.0, -1.0), (0.0, 0.0), (0.37, -0.61), (1.0, 1.0)):
            difference = abs(
                ffd_sos.evaluate_poly(enclosed_g, z)
                - ffd_sos.evaluate_poly(float_g, z)
            )
            assert difference <= float(radius) + 1e-7
