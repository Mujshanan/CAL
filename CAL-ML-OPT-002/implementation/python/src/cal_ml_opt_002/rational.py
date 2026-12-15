"""Canonical exact-rational parsing and formatting for the 1D benchmark."""

from __future__ import annotations

import re
from fractions import Fraction

_Q = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:/[1-9][0-9]*)?$")


def format_q(value: Fraction) -> str:
    value = Fraction(value)
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def parse_q(value: object) -> Fraction:
    if not isinstance(value, str) or not _Q.fullmatch(value):
        raise ValueError("rational values must use canonical integer or numerator/denominator strings")
    result = Fraction(value)
    if format_q(result) != value:
        raise ValueError("rational value is not in canonical reduced form")
    return result
