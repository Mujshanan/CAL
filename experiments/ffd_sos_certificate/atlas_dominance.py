"""Exact decision geometry and cost-sign analysis for certified atlas reuse.

The compliance interval is C_ref/(1+eta) <= C <= C_ref/(1-eta).
Cost comparisons use T_atlas - T_RB = A - Q*D; strict dominance
means this difference is negative.
"""
from __future__ import annotations

import math


def _positive_finite(name: str, value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be positive and finite")
    return value


def compliance_interval(reference_compliance: float, eta: float) -> tuple[float, float]:
    """Return the certified multiplicative compliance interval endpoints."""
    c0 = _positive_finite("reference_compliance", reference_compliance)
    eta = float(eta)
    if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
        raise ValueError("eta must be finite and satisfy 0 <= eta < 1")
    return c0 / (1.0 + eta), c0 / (1.0 - eta)


def is_undecided(reference_compliance: float, eta: float, limit: float) -> bool:
    """Whether the compliance limit lies in the closed certified interval."""
    limit = _positive_finite("limit", limit)
    lower, upper = compliance_interval(reference_compliance, eta)
    return lower <= limit <= upper


def log_margin_band(eta: float) -> tuple[float, float, float, float]:
    """Return (lower_delta, upper_delta, shifted_center, half_width).

    For x=log(C_ref)-log(C_limit), undecided iff
    log(1-eta) <= x <= log(1+eta).
    The equivalent symmetric band is |x-center| <= half_width.
    """
    eta = float(eta)
    if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
        raise ValueError("eta must be finite and satisfy 0 <= eta < 1")
    lower = math.log1p(-eta)
    upper = math.log1p(eta)
    center = 0.5 * (lower + upper)
    half_width = 0.5 * (upper - lower)
    return lower, upper, center, half_width


def cellwise_fallback_probability(cells) -> float:
    """Compute exact-partition fallback mass from constant cell references.

    Each cell is (measure, reference_compliance, eta).  The measure is
    mu(Z_alpha); reference_compliance and eta are constant on that cell.
    The strict lower margin endpoint matches the pass-first decision rule.
    This is a discrete cell sum, not a density approximation.
    """
    total_mass = 0.0
    fallback_mass = 0.0
    for measure, reference_compliance, eta in cells:
        measure = float(measure)
        if not math.isfinite(measure) or measure < 0.0:
            raise ValueError("cell measure must be finite and nonnegative")
        c_ref = _positive_finite("reference_compliance", reference_compliance)
        eta = float(eta)
        if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
            raise ValueError("eta must be finite and satisfy 0 <= eta < 1")
        total_mass += measure
        x = math.log(c_ref)  # limit is normalized to C_max=1 below
        # The caller supplies margins as log(C_ref/C_max) via the
        # four-field form when the compliance limit is not one.
        if math.log1p(-eta) < x <= math.log1p(eta):
            fallback_mass += measure
    if not math.isclose(total_mass, 1.0, rel_tol=1e-10, abs_tol=1e-12):
        raise ValueError("cell measures must sum to one")
    return fallback_mass


def cellwise_fallback_probability_from_margins(cells) -> float:
    """Compute sum mu(Z_alpha) 1[log(1-eta)<x_alpha<=log(1+eta)].

    Each cell is (measure, log_margin, eta).  No within-cell density is
    assumed; margins are constant on each registered cell.
    """
    total_mass = fallback_mass = 0.0
    for measure, x, eta in cells:
        measure, x, eta = float(measure), float(x), float(eta)
        if not math.isfinite(measure) or measure < 0.0:
            raise ValueError("cell measure must be finite and nonnegative")
        if not math.isfinite(x):
            raise ValueError("log_margin must be finite")
        if not math.isfinite(eta) or not 0.0 <= eta < 1.0:
            raise ValueError("eta must be finite and satisfy 0 <= eta < 1")
        total_mass += measure
        if math.log1p(-eta) < x <= math.log1p(eta):
            fallback_mass += measure
    if not math.isclose(total_mass, 1.0, rel_tol=1e-10, abs_tol=1e-12):
        raise ValueError("cell measures must sum to one")
    return fallback_mass


def compare_dominance(A: float, D: float, query_count: float) -> dict:
    """Evaluate strict dominance from delta_cost=A-Q*D for all signs of D."""
    A, D, Q = float(A), float(D), float(query_count)
    if not all(math.isfinite(v) for v in (A, D, Q)):
        raise ValueError("A, D, and query_count must be finite")
    if Q < 0.0:
        raise ValueError("query_count must be nonnegative")
    delta = A - Q * D
    dominates = delta < 0.0
    if D > 0.0:
        regime = "EVENTUAL_DOMINANCE_AS_QUERY_COUNT_GROWS"
        threshold = A / D
        condition = f"Q > {threshold}"
    elif D == 0.0:
        regime = "QUERY_COUNT_NEUTRAL"
        threshold = None
        condition = "A < 0"
    else:
        regime = "DOMINANCE_DECREASES_WITH_QUERY_COUNT"
        threshold = A / D
        condition = f"Q < {threshold}" if A < 0.0 else "never for Q >= 0"
    return {
        "delta_cost_atlas_minus_rb": delta,
        "atlas_strictly_dominates": dominates,
        "denominator_regime": regime,
        "query_threshold": threshold,
        "strict_condition": condition,
    }


def fallback_threshold(p_rb: float, c_on: float, c_rb: float,
                       c_reuse: float, c_off: float) -> float:
    """Largest p_atlas allowed by the per-query cost inequality."""
    p_rb, c_off = float(p_rb), _positive_finite("c_off", c_off)
    c_on, c_rb, c_reuse = map(float, (c_on, c_rb, c_reuse))
    if not all(math.isfinite(v) for v in (p_rb, c_on, c_rb, c_reuse)):
        raise ValueError("costs and p_rb must be finite")
    return p_rb + (c_on + c_rb - c_reuse) / c_off
