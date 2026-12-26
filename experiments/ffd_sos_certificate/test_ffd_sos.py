import importlib.util
import sys
from pathlib import Path

import numpy as np

MODULE_PATH = Path(__file__).with_name("ffd_sos.py")
SPEC = importlib.util.spec_from_file_location("ffd_sos", MODULE_PATH)
ffd = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = ffd
SPEC.loader.exec_module(ffd)


def test_mesh_dof_and_load_contract():
    model = ffd.FFDPlate(4, 2, (0.2, 0.1))
    assert model.ndof == 30
    assert len(model.fixed) == 6
    assert len(model.free) == 24
    assert np.count_nonzero(model.p) == 1
    assert model.p.min() == -1.0


def test_element_jacobians_positive_on_box_samples():
    model = ffd.FFDPlate(4, 2)
    for z in [(-1,-1), (-1,1), (1,-1), (1,1), (0,0)]:
        data = model.element_data(z)
        assert len(data) == 4 * model.nx * model.ny
        assert all(np.isfinite(det) and det > 0 for _,_,det in data)


def test_exact_stiffness_symmetric_positive_definite():
    model = ffd.FFDPlate(4, 2, (0.2, 0.1))
    K = model.exact_stiffness((0.0,0.0))
    assert np.allclose(K, K.T, rtol=1e-11, atol=1e-11)
    assert np.linalg.eigvalsh(K).min() > 0


def test_compliance_is_finite_and_positive():
    model = ffd.FFDPlate(4, 2, (0.2, 0.1))
    value = model.omega((0.0,0.0))
    assert np.isfinite(value)
    assert value > 0


def test_original_large_box_is_rejected_at_invalid_corner():
    model = ffd.FFDPlate(4, 2, (1.5, 0.3))
    try:
        model.element_data((-1.0, -1.0))
    except ValueError as exc:
        assert "Jacobian" in str(exc)
    else:
        raise AssertionError("inadmissible box corner was not rejected")



def test_elementwise_remainder_majorant_on_diagnostic_grid():
    model = ffd.FFDPlate(2, 2, (0.2, 0.1))
    _, theta = model.build_upper_surrogate(order=3)
    assert theta < 1
    assert model.remainder_records
    assert model.numerator_identity_residual <= 1e-9
    assert np.linalg.eigvalsh(ffd.D).min() >= -1e-12
    assert ffd.QUADRATURE_WEIGHT > 0
    assert all(rho >= 0 and bound >= 0 and correction >= 0
               for rho, bound, correction in model.remainder_records)
    for x in np.linspace(-1, 1, 5):
        for y in np.linspace(-1, 1, 5):
            delta = model.Ks((x, y)) - model.exact_stiffness((x, y))
            assert np.linalg.eigvalsh((delta + delta.T) / 2).min() >= -1e-8


def test_constant_and_linear_vector_bases():
    assert ffd.monomials_u(0) == [(0, 0)]
    assert ffd.monomials_u(1) == [(0, 0), (0, 1), (1, 0)]


def test_sparse_clarabel_sos_coefficient_matching():
    # (1 + x^2 + y^2)^2 has an exact box lower bound of one.
    polynomial = {
        (0, 0): 1.0,
        (2, 0): 2.0,
        (0, 2): 2.0,
        (4, 0): 1.0,
        (2, 2): 2.0,
        (0, 4): 1.0,
    }
    lower, status, grams = ffd.sos_lower_bound(polynomial)
    assert status == "Solved"
    assert lower > 0.999
    assert len(grams) == 4
    assert all(np.allclose(G, G.T, atol=1e-12) for G in grams)
    assert min(np.linalg.eigvalsh(G).min() for G in grams) >= -1e-7
    assert ffd.sos_identity_residual(polynomial, lower, grams) <= 1e-6
