import math

import pytest

from dominance_regime import (
    atlas_strictly_dominates,
    cost_coefficients,
    cellwise_fallback_probability,
    log_band_parameters,
    log_margin_is_undecided,
    query_count_regime,
)


def test_log_undecided_band_matches_original_interval():
    c_ref, c_limit, eta = 1.7, 1.5, 0.12
    interval = (c_ref / (1 + eta), c_ref / (1 - eta))
    expected = interval[0] <= c_limit < interval[1]
    assert log_margin_is_undecided(c_ref, c_limit, eta) is expected
    assert not log_margin_is_undecided(c_ref, interval[1], eta)


def test_exact_log_band_is_shifted_and_symmetric_about_its_centre():
    eta = 0.2
    shift, half_width = log_band_parameters(eta)
    assert shift == pytest.approx(0.5 * math.log(1 - eta**2))
    assert half_width == pytest.approx(math.atanh(eta))
    assert half_width > eta
    assert shift < 0


def test_zero_eta_has_no_nonzero_width_band():
    assert not log_margin_is_undecided(2.0, 2.0, 0.0)
    assert not log_margin_is_undecided(2.0, 2.00001, 0.0)
    assert log_band_parameters(0.0) == (0.0, 0.0)


def test_exact_cellwise_fallback_probability_uses_half_open_margin_band():
    eta = 0.2
    lo, hi = math.log1p(-eta), math.log1p(eta)
    cells = [(0.2, lo, eta), (0.3, hi, eta), (0.5, 0.0, eta)]
    assert cellwise_fallback_probability(cells) == pytest.approx(0.8)


def test_exact_cellwise_fallback_probability_requires_partition_mass_one():
    with pytest.raises(ValueError):
        cellwise_fallback_probability([(0.4, 0.0, 0.2)])


def test_cost_coefficients_match_a_minus_qd_model():
    a, d = cost_coefficients(
        reference_count=16, rb_reference_count=4,
        offline_solve_cost=2, atlas_certification_cost=5,
        rb_certification_cost=3, online_cost=0.2,
        rb_online_cost=0.4, reuse_cost=0.1,
        atlas_fallback_rate=0.1, rb_fallback_rate=0.2,
    )
    assert a == pytest.approx(26.0)
    assert d == pytest.approx(0.7)
    assert atlas_strictly_dominates(a, d, 40)
    assert not atlas_strictly_dominates(a, d, 30)


@pytest.mark.parametrize(
    ("a", "d", "regime", "threshold"),
    [
        (4.0, 2.0, "Q_ABOVE_THRESHOLD", 2.0),
        (-4.0, 2.0, "ALL_NONNEGATIVE_Q", -2.0),
        (-4.0, 0.0, "ALL_NONNEGATIVE_Q", None),
        (4.0, 0.0, "NO_STRICT_DOMINANCE", None),
        (-4.0, -2.0, "Q_BELOW_THRESHOLD", 2.0),
        (4.0, -2.0, "NO_STRICT_DOMINANCE", None),
        (0.0, 2.0, "Q_ABOVE_THRESHOLD", 0.0),
        (0.0, -2.0, "NO_STRICT_DOMINANCE", None),
    ],
)
def test_all_denominator_sign_regimes(a, d, regime, threshold):
    result = query_count_regime(a, d)
    assert result["regime"] == regime
    assert result["threshold"] == threshold


def test_nonpositive_denominator_does_not_automatically_mean_dominance():
    assert not atlas_strictly_dominates(1.0, 0.0, 1000)
    assert not atlas_strictly_dominates(1.0, -1.0, 0)
    assert atlas_strictly_dominates(-1.0, 0.0, 1000)
    assert atlas_strictly_dominates(-1.0, -1.0, 0)
    assert not atlas_strictly_dominates(-1.0, -1.0, 2)
