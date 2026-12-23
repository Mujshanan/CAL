"""Conservative binary64 primitive enclosures for CAL numerical checks.

These helpers are implemented but are not yet wired into the verifier's
verdict path. They return None whenever an operand, rounded result, or
required adjacent endpoint is non-finite, or when division is outside its
nonnegative-numerator/positive-denominator domain.
"""
from __future__ import annotations

import math


def next_up_finite(value: float) -> float | None:
    if not math.isfinite(value):
        return None
    endpoint = math.nextafter(value, math.inf)
    return endpoint if math.isfinite(endpoint) else None


def next_down_finite(value: float) -> float | None:
    if not math.isfinite(value):
        return None
    endpoint = math.nextafter(value, -math.inf)
    return endpoint if math.isfinite(endpoint) else None


def add_up(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    rounded = a + b
    return next_up_finite(rounded)


def add_down(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    rounded = a + b
    return next_down_finite(rounded)


def sub_down(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    rounded = a - b
    return next_down_finite(rounded)


def mul_down(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    rounded = a * b
    return next_down_finite(rounded)


def mul_up(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    rounded = a * b
    return next_up_finite(rounded)


def div_down(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b) and a >= 0.0 and b > 0.0):
        return None
    rounded = a / b
    return next_down_finite(rounded)


def div_up(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b) and a >= 0.0 and b > 0.0):
        return None
    rounded = a / b
    return next_up_finite(rounded)


def gershgorin_row(
    diagonal: float, off_diagonal: list[float] | tuple[float, ...]
) -> tuple[float, float] | None:
    """Return conservative lower/upper row endpoints, or None to abstain."""
    if not math.isfinite(diagonal):
        return None
    row_sum_upper = 0.0
    for value in off_diagonal:
        if not math.isfinite(value):
            return None
        next_sum = add_up(row_sum_upper, abs(value))
        if next_sum is None:
            return None
        row_sum_upper = next_sum
    lower = sub_down(diagonal, row_sum_upper)
    upper = add_up(diagonal, row_sum_upper)
    if lower is None or upper is None:
        return None
    return lower, upper

def gershgorin_global(
    rows: list[tuple[float, list[float] | tuple[float, ...]]],
) -> tuple[float, float] | None:
    """Enclose global Gershgorin spectral endpoints; None means ABSTAIN."""
    if not rows:
        return None
    lower_bounds: list[float] = []
    upper_bounds: list[float] = []
    for diagonal, off_diagonal in rows:
        endpoints = gershgorin_row(diagonal, off_diagonal)
        if endpoints is None:
            return None
        lower_bounds.append(endpoints[0])
        upper_bounds.append(endpoints[1])
    return min(lower_bounds), max(upper_bounds)


def condition_number_upper(lower: float, upper: float) -> float | None:
    """Conservative kappa_2 upper bound for a certified positive lower bound."""
    if not (math.isfinite(lower) and math.isfinite(upper) and lower > 0.0 and upper >= 0.0):
        return None
    return div_up(upper, lower)
