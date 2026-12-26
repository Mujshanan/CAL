import math

import pytest

from atlas_dominance import (
    cellwise_fallback_probability_from_margins,
    compare_dominance,
    compliance_interval,
    fallback_threshold,
    is_undecided,
    log_margin_band,
)


def test_exact_log_band_is_asymmetric_and_matches_interval():
    eta = 0.2
    lower, upper = compliance_interval(100.0, eta)
    assert lower == pytest.approx(100.0 / 1.2)
    assert upper == pytest.approx(100.0 / 0.8)
    assert is_undecided(100.0, eta, lower)
    assert not is_undecided(100.0, eta, upper)
    assert not is_undecided(100.0, eta, lower * 0.999)
    lo, hi, center, half = log_margin_band(eta)
    assert lo == pytest.approx(math.log1p(-eta))
    assert hi == pytest.approx(math.log1p(eta))
    assert center == pytest.approx(0.5 * (lo + hi))
    assert half == pytest.approx(math.atanh(eta))
    assert not math.isclose(abs(lo), hi)


def test_cellwise_fallback_probability_uses_exact_half_open_band():
    eta = 0.2
    lo, hi = math.log1p(-eta), math.log1p(eta)
    cells = [
        (0.2, lo, eta),       # strict lower endpoint: not undecided
        (0.3, hi, eta),       # upper endpoint: undecided
        (0.1, 0.0, eta),      # interior: undecided
        (0.4, hi + 1e-6, eta) # outside: not undecided
    ]
    assert cellwise_fallback_probability_from_margins(cells) == pytest.approx(0.4)


def test_cellwise_probability_requires_normalized_partition():
    with pytest.raises(ValueError):
        cellwise_fallback_probability_from_margins([(0.5, 0.0, 0.2)])


@pytest.mark.parametrize(
    "A,D,Q,expected",
    [
        (10.0, 2.0, 6.0, True),
        (10.0, 2.0, 5.0, False),
        (-2.0, 0.0, 100.0, True),
        (2.0, 0.0, 100.0, False),
        (-10.0, -2.0, 2.0, True),
        (-10.0, -2.0, 6.0, False),
        (10.0, -2.0, 0.0, False),
    ],
)
def test_cost_sign_cases(A, D, Q, expected):
    result = compare_dominance(A, D, Q)
    assert result["atlas_strictly_dominates"] is expected
    assert result["delta_cost_atlas_minus_rb"] == pytest.approx(A - Q * D)


def test_fallback_threshold_and_invalid_inputs():
    assert fallback_threshold(0.1, 2.0, 3.0, 1.0, 10.0) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        compliance_interval(1.0, 1.0)
    with pytest.raises(ValueError):
        compare_dominance(1.0, 1.0, -1.0)
