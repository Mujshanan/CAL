"""Exact decision and cost algebra for certified-atlas dominance.

The functions here implement the analytical model only. They do not turn
floating-point FEM estimates into certificates or estimate a query density.
"""
from __future__ import annotations

import math
from typing import Literal


def _positive_finite(name: str, value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and positive")
    return value


def log_margin_is_undecided(
    reference_compliance: float,
    compliance_limit: float,
    eta: float,
) -> bool:
    """Test exact interval membership in logarithmic coordinates.

    The interval is [C_alpha/(1+eta), C_alpha/(1-eta)].
    Its log-margin bounds are log(1-eta) and log(1+eta), which
    are asymmetric around zero.
    """
    c_ref = _positive_finite("reference_compliance", reference_compliance)
    c_lim = _positive_finite("compliance_limit", compliance_limit)
    eta = float(eta)
    if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
        raise ValueError("eta must be finite and lie in [0, 1)")
    margin = math.log(c_ref) - math.log(c_lim)
    return math.log1p(-eta) <= margin <= math.log1p(eta)


def log_band_parameters(eta: float) -> tuple[float, float]:
    """Return (centre shift, half-width) of the exact symmetric log band."""
    eta = float(eta)
    if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
        raise ValueError("eta must be finite and lie in [0, 1)")
    centre_shift = 0.5 * math.log1p(-(eta * eta))
    half_width = math.atanh(eta)
    return centre_shift, half_width


def cellwise_fallback_probability(cells) -> float:
    """Compute fallback mass for a partition with constant cell margins.

    Each item is (cell_measure, log_margin, eta).  This is the exact
    discrete sum; no within-cell density is assumed.
    """
    total = fallback = 0.0
    for measure, margin, eta in cells:
        measure, margin, eta = float(measure), float(margin), float(eta)
        if not math.isfinite(measure) or measure < 0.0:
            raise ValueError("cell measure must be finite and nonnegative")
        if not math.isfinite(margin):
            raise ValueError("log margin must be finite")
        if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
            raise ValueError("eta must be finite and lie in [0, 1)")
        total += measure
        if math.log1p(-eta) < margin <= math.log1p(eta):
            fallback += measure
    if not math.isclose(total, 1.0, rel_tol=1e-10, abs_tol=1e-12):
        raise ValueError("cell measures must sum to one")
    return fallback


def cost_coefficients(
    *,
    reference_count: float,
    rb_reference_count: float,
    offline_solve_cost: float,
    atlas_certification_cost: float,
    rb_certification_cost: float,
    online_cost: float,
    rb_online_cost: float,
    reuse_cost: float,
    atlas_fallback_rate: float,
    rb_fallback_rate: float,
) -> tuple[float, float]:
    """Return A,D such that T_atlas - T_RB = A - Q*D."""
    c_off = _positive_finite("offline_solve_cost", offline_solve_cost)
    p_a = float(atlas_fallback_rate)
    p_r = float(rb_fallback_rate)
    if not (math.isfinite(p_a) and math.isfinite(p_r)
            and 0.0 <= p_a <= 1.0 and 0.0 <= p_r <= 1.0):
        raise ValueError("fallback rates must be finite probabilities")
    a = (
        (float(reference_count) - float(rb_reference_count)) * c_off
        + float(atlas_certification_cost) - float(rb_certification_cost)
    )
    d = (
        float(online_cost) + float(rb_online_cost) - float(reuse_cost)
        + (p_r - p_a) * c_off
    )
    if not math.isfinite(a) or not math.isfinite(d):
        raise ValueError("cost coefficients must be finite")
    return a, d


def atlas_strictly_dominates(a: float, d: float, query_count: float) -> bool:
    """Evaluate T_atlas < T_RB for Q >= 0 using A-QD < 0."""
    a, d, q = float(a), float(d), float(query_count)
    if not all(math.isfinite(x) for x in (a, d, q)) or q < 0.0:
        raise ValueError("A,D must be finite and Q must be finite and nonnegative")
    return a - q * d < 0.0


def query_count_regime(a: float, d: float) -> dict[str, float | str | bool | None]:
    """Describe the strict-dominance set over real query counts Q >= 0."""
    a, d = float(a), float(d)
    if not math.isfinite(a) or not math.isfinite(d):
        raise ValueError("A and D must be finite")
    if d > 0.0:
        threshold = a / d
        return {
            "regime": "ALL_NONNEGATIVE_Q" if a < 0.0 else "Q_ABOVE_THRESHOLD",
            "threshold": threshold,
            "strict_at_q_zero": a < 0.0,
            "condition": "Q > A/D" if a >= 0.0 else "all Q >= 0",
        }
    if d == 0.0:
        return {
            "regime": "ALL_NONNEGATIVE_Q" if a < 0.0 else "NO_STRICT_DOMINANCE",
            "threshold": None,
            "strict_at_q_zero": a < 0.0,
            "condition": "all Q >= 0" if a < 0.0 else "never",
        }
    if a < 0.0:
        threshold = a / d
        return {
            "regime": "Q_BELOW_THRESHOLD",
            "threshold": threshold,
            "strict_at_q_zero": True,
            "condition": "0 <= Q < A/D",
        }
    return {
        "regime": "NO_STRICT_DOMINANCE",
        "threshold": None,
        "strict_at_q_zero": False,
        "condition": "never",
    }
