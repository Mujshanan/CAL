import numpy as np

from exact_sos import certify_sos_lower_bound


def test_exact_rational_discharge_pays_for_shift_and_identity_residual():
    grams = [
        np.zeros((6, 6)),
        np.zeros((3, 3)),
        np.zeros((3, 3)),
        np.zeros((1, 1)),
    ]
    # A degree-four zero coefficient fixes the required four-localizer basis.
    g = {(0, 0): 1.0, (4, 0): 0.0}
    result = certify_sos_lower_bound(g, 1.0, grams)
    assert result["exact_ldlt_positive_definite"] is True
    assert result["certified_lower"] < 1
    assert result["certified_lower"] > 0.999
    assert result["identity_residual_l1"] >= 0


def test_exact_rational_discharge_repairs_small_negative_gram_eigenvalue():
    grams = [
        np.diag([-1e-7, 0, 0, 0, 0, 0]),
        np.zeros((3, 3)),
        np.zeros((3, 3)),
        np.zeros((1, 1)),
    ]
    g = {(0, 0): 1.0, (4, 0): 0.0}
    result = certify_sos_lower_bound(g, 1.0, grams)
    assert result["original_min_eigenvalues"][0] < 0
    assert result["diagonal_shift"] > 1e-7
    assert result["exact_ldlt_positive_definite"] is True
    assert result["certified_lower_float"] < 1.0



def test_exact_rational_discharge_subtracts_external_coefficient_radius():
    grams = [
        np.zeros((6, 6)),
        np.zeros((3, 3)),
        np.zeros((3, 3)),
        np.zeros((1, 1)),
    ]
    g = {(0, 0): 1.0, (4, 0): 0.0}
    baseline = certify_sos_lower_bound(g, 1.0, grams)
    radius = 1e-6
    enclosed = certify_sos_lower_bound(
        g, 1.0, grams, coefficient_error_l1=radius
    )
    assert enclosed["coefficient_error_l1"] == __import__("fractions").Fraction("1e-06")
    assert baseline["certified_lower"] - enclosed["certified_lower"] == (
        enclosed["coefficient_error_l1"]
    )


def test_exact_rational_discharge_rejects_negative_coefficient_radius():
    grams = [
        np.zeros((6, 6)),
        np.zeros((3, 3)),
        np.zeros((3, 3)),
        np.zeros((1, 1)),
    ]
    g = {(0, 0): 1.0, (4, 0): 0.0}
    import pytest
    with pytest.raises(ValueError, match="nonnegative"):
        certify_sos_lower_bound(g, 1.0, grams, coefficient_error_l1=-1e-8)


def test_reported_float_lower_bound_is_rounded_down():
    grams = [
        np.zeros((6, 6)),
        np.zeros((3, 3)),
        np.zeros((3, 3)),
        np.zeros((1, 1)),
    ]
    g = {(0, 0): 1.0, (4, 0): 0.0}
    result = certify_sos_lower_bound(g, 1.0, grams)
    from fractions import Fraction
    assert Fraction.from_float(result["certified_lower_float"]) <= result["certified_lower"]
