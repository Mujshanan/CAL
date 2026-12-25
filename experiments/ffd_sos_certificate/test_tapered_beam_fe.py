import importlib.util
from pathlib import Path

import numpy as np

MODULE = Path(__file__).with_name("tapered_beam_fe.py")
SPEC = importlib.util.spec_from_file_location("tapered_beam_fe", MODULE)
fe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fe)


def test_tapered_beam_q4_stiffness_is_symmetric_positive_definite():
    model = fe.TaperedBeamFE(nx=4, ny=2, m=4)
    for z in (np.zeros(4), np.array([1.0, -1.0, 1.0, -1.0])):
        K = model.stiffness(z)
        assert np.allclose(K, K.T, rtol=1e-11, atol=1e-11)
        eigmin = np.linalg.eigvalsh((K + K.T) / 2).min()
        assert eigmin > 0.0


def test_tapered_beam_compliance_is_finite_positive_and_parameter_dependent():
    model = fe.TaperedBeamFE(nx=4, ny=2, m=4)
    values = [model.compliance(z) for z in (
        np.zeros(4),
        np.array([1.0, 1.0, 1.0, 1.0]),
        np.array([-1.0, -1.0, -1.0, -1.0]),
    )]
    assert all(np.isfinite(v) and v > 0 for v in values)
    assert max(values) - min(values) > 1e-8


def test_sobol_candidate_is_feasible_and_reproducible():
    model = fe.TaperedBeamFE(nx=3, ny=2, m=4)
    z1, v1, n1 = model.sobol_candidates(power=3, seed=17)
    z2, v2, n2 = model.sobol_candidates(power=3, seed=17)
    assert n1 == n2 == 9
    assert np.all(np.abs(z1) <= 1.0)
    assert np.array_equal(z1, z2)
    assert v1 == v2
    assert np.isfinite(v1) and v1 > 0
