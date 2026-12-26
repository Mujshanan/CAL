"""Tests for the exact-rational bounded compliance reuse witness."""
from fractions import Fraction as Q

import pytest

from bounded_reuse import certify_reuse_2x2, demo


def test_demo_is_an_exact_rational_reuse_certificate():
    result = demo()
    assert result["status"] == "EXACT_RATIONAL_WITNESS_PASS"
    assert result["operator_lower_psd"] and result["operator_upper_psd"]
    assert result["reference_solves_reused"] is True
    assert all(isinstance(result[key], Q) for key in (
        "eta", "rho", "reference_compliance", "perturbed_compliance_exact",
        "reuse_lower", "reuse_upper", "load_energy", "load_bound_squared"))
    assert result["reuse_lower"] <= result["perturbed_compliance_exact"]
    assert result["perturbed_compliance_exact"] <= result["reuse_upper"]


def test_rejects_an_invalid_operator_bound():
    K0 = [[Q(4), Q(1)], [Q(1), Q(3)]]
    f0 = [Q(1), Q(2)]
    dK = [[Q(2), Q(0)], [Q(0), Q(0)]]
    with pytest.raises(ValueError, match="Loewner witness"):
        certify_reuse_2x2(K0, f0, dK, [Q(0), Q(0)], Q(1, 10), Q(0))


def test_rejects_an_invalid_load_bound():
    K0 = [[Q(4), Q(1)], [Q(1), Q(3)]]
    f0 = [Q(1), Q(2)]
    with pytest.raises(ValueError, match="load perturbation"):
        certify_reuse_2x2(
            K0, f0, [[Q(0), Q(0)], [Q(0), Q(0)]],
            [Q(1), Q(0)], Q(0), Q(1, 100))
