"""Independent exact-rational oracle for candidate binary64 outward primitives.

This module is test-only. It deliberately does not import production verifier
helpers. Fraction.from_float interprets each finite binary64 operand exactly;
the arithmetic oracle therefore does not repeat the production float
calculation when deciding whether the proposed one-neighbour enclosure
contains the exact real result.
"""
from __future__ import annotations

from fractions import Fraction
import math
import random
import struct
from collections.abc import Callable


def exact(value: float) -> Fraction:
    if not math.isfinite(value):
        raise ValueError("oracle operands must be finite binary64 values")
    return Fraction.from_float(value)


def _candidate_enclosure(a: float, b: float, op: Callable[[float, float], float]):
    """Candidate only: RN binary64 operation expanded by one neighbour."""
    rounded = op(a, b)
    if not math.isfinite(rounded):
        return None
    lo = math.nextafter(rounded, -math.inf)
    hi = math.nextafter(rounded, math.inf)
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return None
    return lo, hi


def _contained(a: float, b: float, operation: str) -> bool:
    x, y = exact(a), exact(b)
    if operation == "add":
        target = x + y

        def op(p: float, q: float) -> float:
            return p + q

    elif operation == "sub":
        target = x - y

        def op(p: float, q: float) -> float:
            return p - q

    elif operation == "div":
        if y == 0:
            return True  # Production contract must abstain on zero denominator.
        target = x / y

        def op(p: float, q: float) -> float:
            return p / q

    else:
        raise AssertionError(operation)

    enclosure = _candidate_enclosure(a, b, op)
    if enclosure is None:
        # Non-finite rounded results/endpoints are explicitly outside the
        # candidate's supported domain and must map to ABSTAIN.
        return True
    lo, hi = map(exact, enclosure)
    return lo <= target <= hi


def _from_bits(bits: int) -> float:
    return struct.unpack(">d", bits.to_bytes(8, "big"))[0]


def test_curated_binary64_boundaries_are_enclosed():
    values = [
        0.0,
        -0.0,
        math.ulp(0.0),
        -math.ulp(0.0),
        math.nextafter(math.ulp(0.0), math.inf),
        -math.nextafter(math.ulp(0.0), math.inf),
        2.0**-1022,
        -(2.0**-1022),
        0.5,
        -0.5,
        1.0,
        -1.0,
        math.nextafter(1.0, math.inf),
        math.nextafter(1.0, -math.inf),
        2.0**500,
        -(2.0**500),
        math.nextafter(float.fromhex("0x1.fffffffffffffp+1023"), 0.0),
        float.fromhex("0x1.fffffffffffffp+1023"),
        -float.fromhex("0x1.fffffffffffffp+1023"),
    ]
    for a in values:
        for b in values:
            for operation in ("add", "sub", "div"):
                assert _contained(a, b, operation), (operation, a.hex(), b.hex())


def test_deterministic_random_finite_bit_patterns_are_enclosed():
    rng = random.Random(0xCA1B1A64)
    checked = 0
    while checked < 2500:
        a = _from_bits(rng.getrandbits(64))
        b = _from_bits(rng.getrandbits(64))
        if not (math.isfinite(a) and math.isfinite(b)):
            continue
        for operation in ("add", "sub", "div"):
            assert _contained(a, b, operation), (operation, a.hex(), b.hex())
        checked += 1


def test_oracle_decodes_binary64_as_exact_rational():
    assert exact(0.5) == Fraction(1, 2)
    assert exact(-0.0) == 0
    smallest = math.ulp(0.0)
    assert exact(smallest) == Fraction(1, 2**1074)
