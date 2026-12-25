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
