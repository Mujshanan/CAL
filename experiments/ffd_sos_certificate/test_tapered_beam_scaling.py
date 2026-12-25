import importlib.util
from pathlib import Path

import numpy as np

MODULE = Path(__file__).with_name("tapered_beam_scaling.py")
SPEC = importlib.util.spec_from_file_location("tapered_beam_scaling", MODULE)
tapered = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tapered)


def test_tapered_beam_theta_is_bounded_across_parameter_counts_and_meshes():
    for m in (4, 6, 8):
        values = []
        for nx in (16, 32, 64):
            model = tapered.TaperedBeam(nx, 2, m, amplitude=0.20)
            theta, det_lower, nq = model.theta_and_det_lower()
            assert theta < 1.0
            assert det_lower > 0.0
            assert nq == 4 * nx * 2
            model.check_affine_identity(samples=8)
            values.append(theta)
        # The chosen local hat basis has bounded overlap; mesh refinement
        # must not inflate the l1 determinant perturbation bound.
        assert max(values) - min(values) < 2e-10
        assert abs(max(values) - 0.20) < 2e-10


def test_tapered_beam_reciprocal_order_is_mesh_independent_for_this_geometry():
    orders = set()
    for m in (4, 6, 8):
        for nx in (16, 32, 64):
            theta, _, _ = tapered.TaperedBeam(nx, 2, m).theta_and_det_lower()
            orders.add(tapered.reciprocal_order(theta, remainder=0.01))
    assert orders == {3}


def test_tapered_beam_rejects_invalid_parameter_box():
    model = tapered.TaperedBeam(16, 2, 4)
    try:
        model.coordinates(np.array([1.1, 0, 0, 0]))
    except ValueError:
        pass
    else:
        raise AssertionError("out-of-box FFD parameters must be rejected")
