from fractions import Fraction as F

import pytest

from family_b import C, PropF
from family_b_cell_intervals import certify_family_b_cell


def test_family_b_cell_assembly_proves_positive_jacobians_and_returns_uniform_eta():
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    result = certify_family_b_cell(
        model,
        ((F(-1, 2), F(1, 2)), (F(-1, 2), F(1, 2))),
        dps=50,
        inverse_digits=12,
        include_proof_matrices=False,
    )
    assert result["jacobian_lower"] != "0"
    assert F(result["jacobian_lower"]) > 0
    assert F(result["reference_jacobian_lower"]) > 0
    assert result["free_dofs"] == len(model.FREE)
    assert result["status"] in {
        "CERTIFIED", "ABSTAIN_ETA_NOT_BELOW_ONE"
    }
    assert F(result["inverse_residual_frobenius_upper"]) < 1
    assert F(result["eta"]) >= 0


def test_family_b_cell_assembly_rejects_out_of_box_and_bad_precision():
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    with pytest.raises(ValueError, match="sub-box"):
        certify_family_b_cell(model, ((-2, 0), (-1, 1)))
    with pytest.raises(ValueError, match="dps"):
        certify_family_b_cell(model, ((-1, 1), (-1, 1)), dps=10)
