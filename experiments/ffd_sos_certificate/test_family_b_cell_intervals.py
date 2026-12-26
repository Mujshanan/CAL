from fractions import Fraction as F

import pytest

from family_b import C, PropF
from family_b_cell_intervals import certify_family_b_cell


def test_family_b_cell_assembly_proves_positive_jacobians_and_returns_uniform_eta():
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    result = certify_family_b_cell(
        model,
        ((F(-1, 10000), F(1, 10000)), (F(-1, 10000), F(1, 10000))),
        dps=50,
        inverse_digits=12,
        include_proof_matrices=False,
    )
    assert result["jacobian_lower"] != "0"
    assert F(result["jacobian_lower"]) > 0
    assert F(result["reference_jacobian_lower"]) > 0
    assert result["free_dofs"] == len(model.FREE)
    assert result["status"] == "CERTIFIED"
    assert F(result["inverse_residual_frobenius_upper"]) < 1
    assert F(result["eta"]) < 1
    assert len(result["compliance_interval"]) == 2
    assert len(result["displacement_interval"]) == 2
    K = model.exact_stiffness((0.0, 0.0))
    import numpy as np
    u = np.linalg.solve(K, model.P)
    c = float(model.P @ u)
    load_index = 2*(model.NX*(C.NY+1)+C.NY//2)+1-2*(C.NY+1)
    c_lo, c_hi = map(float, result["compliance_interval"])
    d_lo, d_hi = map(float, result["displacement_interval"])
    assert c_lo - 1e-8 <= c <= c_hi + 1e-8
    assert d_lo - 1e-8 <= u[load_index] <= d_hi + 1e-8


def test_family_b_cell_assembly_rejects_out_of_box_and_bad_precision():
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    with pytest.raises(ValueError, match="sub-box"):
        certify_family_b_cell(model, ((-2, 0), (-1, 1)))
    with pytest.raises(ValueError, match="dps"):
        certify_family_b_cell(model, ((-1, 1), (-1, 1)), dps=10)
