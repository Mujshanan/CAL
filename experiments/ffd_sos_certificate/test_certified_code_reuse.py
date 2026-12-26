"""Tests for exact-rational cell certificates and three-state code decisions."""
from fractions import Fraction as F

import pytest

from certified_code_reuse import certify_cell_from_global_interval, decide_query


def example(delta=F(1, 10)):
    return certify_cell_from_global_interval(
        [[F(1), F(0)], [F(0), F(1)]],
        [F(1), F(0)],
        [[-delta, F(0)], [F(0), -delta]],
        [[delta, F(0)], [F(0), delta]],
        [F(1), F(0)],
        ((F(-1), F(1)), (F(-1), F(1))),
    )


def test_uniform_interval_eta_and_compliance_displacement_enclosures():
    cert = example()
    assert cert.status == "CERTIFIED"
    assert cert.eta < 1
    assert cert.compliance_lower <= F(1) <= cert.compliance_upper
    assert cert.displacement_lower <= F(1) <= cert.displacement_upper
    assert cert.proof["uniformity_source"].startswith("caller-supplied")
    assert cert.proof["load_perturbation_rho"] == 0
    assert cert.proof["reference_stiffness"] == [["1", "0"], ["0", "1"]]
    assert cert.proof["delta_lower"][0][0] == "-1/10"
    assert cert.proof["delta_upper"][1][1] == "1/10"


def test_three_state_pass_fail_and_undecided_for_compliance():
    cert = example()
    passed = decide_query(cert, (0, 0), F(2), F(2))
    failed = decide_query(cert, (0, 0), F(1, 2), F(2))
    undecided = decide_query(cert, (0, 0), F(1), F(2))
    assert passed["state"] == "CERTIFIED_PASS"
    assert failed["state"] == "CERTIFIED_FAIL"
    assert undecided["state"] == "UNDECIDED"
    assert undecided["fallback_required"] is True


def test_three_state_displacement_uses_additive_interval():
    cert = example()
    passed = decide_query(cert, (0, 0), F(2), F(2))
    failed = decide_query(cert, (0, 0), F(2), F(1, 2))
    undecided = decide_query(cert, (0, 0), F(2), F(19, 20))
    assert passed["displacement_state"] == "CERTIFIED_PASS"
    assert failed["displacement_state"] == "CERTIFIED_FAIL"
    assert undecided["displacement_state"] == "UNDECIDED"


def test_out_of_cell_query_is_refused():
    result = decide_query(example(), (F(2), 0), F(2), F(2))
    assert result == {"state": "REFUSED", "reason": "OUT_OF_REGISTERED_CELL"}


def test_eta_not_below_one_abstains():
    cert = example(delta=F(2))
    assert cert.status == "ABSTAIN_ETA_NOT_BELOW_ONE"
    result = decide_query(cert, (0, 0), F(2), F(2))
    assert result["state"] == "ABSTAIN"


def test_rejects_non_spd_reference_and_asymmetric_intervals():
    with pytest.raises(ValueError, match="positive definite"):
        certify_cell_from_global_interval(
            [[1, 2], [2, 1]], [1, 0], [[0, 0], [0, 0]],
            [[0, 0], [0, 0]], [1, 0], ((-1, 1),),
        )
    with pytest.raises(ValueError, match="symmetric"):
        certify_cell_from_global_interval(
            [[1, 0], [0, 1]], [1, 0], [[0, 1], [0, 0]],
            [[0, 1], [0, 0]], [1, 0], ((-1, 1),),
        )
