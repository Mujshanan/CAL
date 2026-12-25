from fractions import Fraction as F

from tapered_beam_trial_bound import (
    certify_compliance_lower_bound,
    interval_gauss_root,
)


def test_gauss_coordinate_interval_is_a_proved_enclosure():
    lo, hi = interval_gauss_root()
    assert lo < hi
    assert 3 * lo * lo < 1 < 3 * hi * hi


def test_small_tapered_beam_variational_bound_is_exact_rational_data():
    result = certify_compliance_lower_bound(
        nx=2, ny=2, m=1, order=2, decimals=8
    )
    assert isinstance(result["compliance_lower"], F)
    assert isinstance(result["trial_energy_upper"], F)
    assert result["coefficient_error"] >= 0
    assert result["theta_max"] < 1
    assert result["quadrature_points"] == 16
    assert result["polynomial_terms"] > 0
