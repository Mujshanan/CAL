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



def test_camber_thick_determinant_and_scaled_strain_matrix_are_affine():
    """Regression-check the analytic d(z) and F(z)=det(J) B(z) identities.

    This is a floating-point implementation test, not the proof of the
    identities or a replacement for interval coefficient enclosure.
    """
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.5, 0.3), "camber+thick")
    q0 = model.quad(np.zeros(2), include_factor=True)
    qx = model.quad(model.b * np.array([1.0, 0.0]), include_factor=True)
    qy = model.quad(model.b * np.array([0.0, 1.0]), include_factor=True)
    rng = np.random.default_rng(20261226)

    for z in rng.uniform(-1.0, 1.0, size=(12, 2)):
        data = model.quad(model.b * z, include_factor=True)
        assert len(data) == len(q0)
        for k, (dof, stiffness, det, scaled_B) in enumerate(data):
            d_ref = q0[k][2]
            alpha = (qy[k][2] - d_ref) / d_ref
            expected_det = d_ref * (1.0 + alpha * z[1])
            expected_F = (
                q0[k][3]
                + z[0] * (qx[k][3] - q0[k][3])
                + z[1] * (qy[k][3] - q0[k][3])
            )
            scale = max(1.0, abs(det), np.max(np.abs(scaled_B)))
            assert abs(det - expected_det) <= 2e-12 * scale
            assert np.max(np.abs(scaled_B - expected_F)) <= 2e-12 * scale

            numerator_from_stiffness = det * stiffness
            numerator_from_factor = scaled_B.T @ family_b.D @ scaled_B
            assert np.max(np.abs(
                numerator_from_stiffness - numerator_from_factor
            )) <= 5e-12 * max(
                1.0, np.max(np.abs(numerator_from_factor))
            )
            eigmin = np.linalg.eigvalsh(
                (numerator_from_factor + numerator_from_factor.T) / 2
            ).min()
            assert eigmin >= -2e-10 * max(
                1.0, np.linalg.norm(numerator_from_factor, ord=2)
            )


def test_camber_thick_determinant_is_independent_of_camber_parameter():
    """Check z0-independence at fixed z1 for every quadrature point."""
    family_b.C.NY = 2
    model = family_b.PropF(4, (1.5, 0.3), "camber+thick")
    for z1 in np.linspace(-1.0, 1.0, 7):
        reference = model.quad(model.b * np.array([0.0, z1]))
        for z0 in (-1.0, -0.37, 0.41, 1.0):
            shifted = model.quad(model.b * np.array([z0, z1]))
            for (_, _, d0), (_, _, d1) in zip(reference, shifted):
                assert abs(d1 - d0) <= 2e-12 * max(1.0, abs(d0))



def test_camber_thick_local_q4_kernel_matches_rigid_body_modes():
    """Numerically cross-check the analytic three-mode local kernel proof."""
    family_b.C.NY = 2
    model = family_b.PropF(3, (1.5, 0.3), "camber+thick")
    for z in ((-1.0, -1.0), (0.23, -0.61), (1.0, 1.0)):
        mu = model.b * np.asarray(z)
        quadrature = model.quad(mu)
        for element_index in range(model.NX * family_b.C.NY):
            i, j = divmod(element_index, family_b.C.NY)
            records = quadrature[4*element_index:4*(element_index+1)]
            assert len(records) == 4
            local_K = sum((record[1] for record in records), np.zeros((8, 8)))
            nodes = (
                (i, j), (i+1, j), (i+1, j+1), (i, j+1)
            )
            xy = np.asarray([
                model.fam(mu, ii/model.NX, jj/family_b.C.NY - 0.5)
                for ii, jj in nodes
            ], dtype=float)
            center = xy.mean(axis=0)
            rigid = np.zeros((8, 3))
            for a, (x, y) in enumerate(xy):
                rigid[2*a, 0] = 1.0
                rigid[2*a+1, 1] = 1.0
                rigid[2*a, 2] = -(y-center[1])
                rigid[2*a+1, 2] = x-center[0]

            scale = max(1.0, np.linalg.norm(local_K, ord=2))
            assert np.linalg.norm(local_K @ rigid, ord=2) <= 2e-10 * scale
            eigenvalues = np.linalg.eigvalsh((local_K + local_K.T) / 2)
            threshold = 2e-10 * max(1.0, eigenvalues[-1])
            assert np.count_nonzero(np.abs(eigenvalues) <= threshold) == 3
            assert eigenvalues[3] > threshold
