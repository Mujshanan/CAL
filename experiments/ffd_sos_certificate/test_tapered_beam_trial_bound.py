from fractions import Fraction as F

import numpy as np
import pytest

from tapered_beam_fe import TaperedBeamFE
from tapered_beam_trial_bound import (
    certify_compliance_lower_bound,
    interval_gauss_root,
    isigned,
)


def test_gauss_coordinate_interval_is_a_proved_enclosure():
    lo, hi = interval_gauss_root()
    assert lo < hi
    assert 3 * lo * lo < 1 < 3 * hi * hi
    neg_lo, neg_hi = isigned((lo, hi), -1)
    assert neg_lo == -hi and neg_hi == -lo
    assert neg_lo < neg_hi


def test_small_tapered_beam_variational_bound_is_exact_rational_data():
    result = certify_compliance_lower_bound(
        nx=2, ny=2, m=1, order=2, decimals=8
    )
    assert isinstance(result["compliance_lower"], F)
    assert isinstance(result["trial_energy_upper"], F)
    assert isinstance(result["compliance_upper"], F)
    assert result["compliance_lower"] <= result["compliance_upper"]
    model = TaperedBeamFE(nx=2, ny=2, m=1)
    reference_compliance = model.compliance(np.zeros(1))
    tolerance = 1e-8 * max(1.0, reference_compliance)
    assert float(result["compliance_lower"]) <= reference_compliance + tolerance
    assert float(result["compliance_upper"]) >= reference_compliance - tolerance
    assert result["inverse_residual_norm_upper"] < 1
    if result["relative_gap_over_lower"] is not None:
        assert result["relative_gap_over_lower"] >= 0
    assert result["coefficient_error"] >= 0
    assert result["theta_max"] < 1
    assert result["quadrature_points"] == 16
    assert result["polynomial_terms"] > 0



def test_certificate_diagnostics_separate_coefficient_and_bernstein_bounds():
    result = certify_compliance_lower_bound(
        nx=2, ny=2, m=2, order=3, decimals=8
    )
    assert result["unsplit_energy_upper"] == (
        result["bernstein_upper_without_coefficient_error"]
        + result["coefficient_error"]
    )
    assert result["subdivision_energy_upper"] == result["trial_energy_upper"]
    assert result["bernstein_subdivision_reduction"] >= 0
    assert result["bernstein_subdivision_leaves"] >= 1
    assert result["coefficient_uncertainty_fraction_of_energy_upper"] >= 0


def test_interval_polynomial_power_rejects_negative_and_noninteger_exponents():
    from tapered_beam_trial_bound import ipoly_constant, ipoly_power

    polynomial = ipoly_constant((F(1), F(1)), 1)
    with pytest.raises(ValueError, match="nonnegative integer"):
        ipoly_power(polynomial, -1, 1)
    with pytest.raises(ValueError, match="nonnegative integer"):
        ipoly_power(polynomial, 1.5, 1)
