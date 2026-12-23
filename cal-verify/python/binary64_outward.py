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


def sub_down(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    rounded = a - b
    return next_down_finite(rounded)


def div_up(a: float, b: float) -> float | None:
    if not (math.isfinite(a) and math.isfinite(b) and a >= 0.0 and b > 0.0):
        return None
    rounded = a / b
    return next_up_finite(rounded)
