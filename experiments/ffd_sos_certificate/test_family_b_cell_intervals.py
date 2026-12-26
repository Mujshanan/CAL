from fractions import Fraction as F

import pytest

from family_b import C, PropF
from family_b_cell_intervals import (
    _bounds, _iv_interval, certify_family_b_cell, decide_cell_query,
)


def test_family_b_cell_assembly_proves_positive_jacobians_and_returns_uniform_eta(tmp_path):
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    result = certify_family_b_cell(
        model,
        ((F(-1, 10000), F(1, 10000)), (F(-1, 10000), F(1, 10000))),
        dps=50,
        inverse_digits=12,
        include_proof_matrices=False, proof_dir=tmp_path, proof_name="tiny_cell",
    )
    assert result["jacobian_lower"] != "0"
    assert F(result["jacobian_lower"]) > 0
    assert F(result["reference_jacobian_lower"]) > 0
    assert result["free_dofs"] == len(model.FREE)
    assert result["status"] == "CERTIFIED"
    assert F(result["inverse_residual_operator_norm_upper"]) < 1
    assert F(result["eta"]) < 1
    assert len(result["compliance_interval"]) == 2
    assert len(result["displacement_interval"]) == 2
    assert result["proof_artifact"]["sha256"]
    import gzip, json
    with gzip.open(result["proof_artifact"]["path"], "rt", encoding="utf-8") as stream:
        proof = json.load(stream)
    assert proof["inverse_candidate_rational"]
    assert proof["reference_matrix_interval"]
    assert proof["delta_matrix_interval"]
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


def test_three_state_decision_and_refusal():
    cert = {
        "status": "CERTIFIED",
        "cell_box": [["-1", "1"], ["-1", "1"]],
        "compliance_interval": ["1", "2"],
        "displacement_interval": ["-1/10", "1/10"],
    }
    assert decide_cell_query(cert, (0, 0), 2, F(1, 10))["state"] == "CERTIFIED_PASS"
    assert decide_cell_query(cert, (0, 0), F(1, 2), 1)["state"] == "CERTIFIED_FAIL"
    assert decide_cell_query(cert, (0, 0), F(3, 2), F(1, 20))["state"] == "UNDECIDED"
    assert decide_cell_query(cert, (2, 0), 2, 1)["reason"] == "OUT_OF_REGISTERED_CELL"
    cert["status"] = "ABSTAIN_ETA_NOT_BELOW_ONE"
    assert decide_cell_query(cert, (0, 0), 2, 1)["state"] == "ABSTAIN"


def test_large_cell_inverse_witness_fails_closed_at_registered_size_cap():
    C.NY = 1
    model = PropF(2, (1.5, 0.3), "camber+thick")
    result = certify_family_b_cell(
        model, ((F(-1, 100), F(1, 100)), (F(-1, 100), F(1, 100))),
        max_free_dofs=4, include_proof_matrices=False,
    )
    assert result["status"] == "ABSTAIN_INVERSE_CERTIFICATION_SIZE_LIMIT"
    assert F(result["jacobian_lower"]) > 0



def test_rational_cell_interval_constructor_encloses_both_endpoints():
    import mpmath as mp

    iv = mp.iv
    old_dps = iv.dps
    iv.dps = 50
    try:
        lower, upper = F(-7, 13), F(11, 17)
        interval = _iv_interval(iv, lower, upper)
        lo, hi = _bounds(interval)
        assert lo <= lower
        assert hi >= upper
        assert lo <= hi
        with pytest.raises(ValueError, match="lower endpoint"):
            _iv_interval(iv, upper, lower)
    finally:
        iv.dps = old_dps
