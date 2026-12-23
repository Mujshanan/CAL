"""Independent exact-rational oracle for candidate binary64 outward primitives.

This module is test-only. It deliberately does not import production verifier
helpers. Fraction.from_float interprets each finite binary64 operand exactly;
the arithmetic oracle therefore does not repeat the production float
calculation when deciding whether the proposed one-neighbour enclosure
contains the exact real result.
"""
from __future__ import annotations

from fractions import Fraction
import json
import math
import random
import struct
import sys
from pathlib import Path
from collections.abc import Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from binary64_outward import (  # noqa: E402
    add_down, add_up, condition_number_upper, div_down, div_up,
    gershgorin_global, gershgorin_row, mul_down, mul_up, sub_down,
)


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


def _upward_add(a: float, b: float) -> float | None:
    rounded = a + b
    if not math.isfinite(rounded):
        return None
    upper = math.nextafter(rounded, math.inf)
    return upper if math.isfinite(upper) else None


def _downward_sub(a: float, b: float) -> float | None:
    rounded = a - b
    if not math.isfinite(rounded):
        return None
    lower = math.nextafter(rounded, -math.inf)
    return lower if math.isfinite(lower) else None


def _upward_add_endpoint(a: float, b: float) -> float | None:
    return _upward_add(a, b)


def _candidate_gershgorin_row(
    diagonal: float, off_diagonal: list[float]
) -> tuple[float, float] | None:
    """Exercise the production row helper; None means unsupported/ABSTAIN."""
    return gershgorin_row(diagonal, off_diagonal)


def _assert_row_enclosure(
    diagonal: float, off_diagonal: list[float]
) -> None:
    exact_radius = sum((exact(abs(value)) for value in off_diagonal), Fraction(0))
    exact_lower = exact(diagonal) - exact_radius
    exact_upper = exact(diagonal) + exact_radius
    candidate = _candidate_gershgorin_row(diagonal, off_diagonal)
    if candidate is None:
        # Overflow or a non-finite outward endpoint is not a certificate.
        return
    lower, upper = map(exact, candidate)
    assert lower <= exact_lower, (diagonal.hex(), [x.hex() for x in off_diagonal])
    assert upper >= exact_upper, (diagonal.hex(), [x.hex() for x in off_diagonal])


def test_gershgorin_rows_enclose_exact_rational_endpoints():
    tiny = math.ulp(0.0)
    largest = float.fromhex("0x1.fffffffffffffp+1023")
    rows = [
        (1.0, []),
        (1.0, [0.25, 0.25, 0.25, 0.25]),
        (1.0, [tiny] * 32),
        (math.nextafter(1.0, math.inf), [0.5, tiny, 0.25]),
        (-1.0, [0.5, 0.25]),
        (largest / 4.0, [largest / 8.0] * 4),
        (largest, [largest]),
        (tiny, [tiny, tiny, tiny]),
        (0.0, [-0.0, tiny, -tiny]),
    ]
    for diagonal, off_diagonal in rows:
        _assert_row_enclosure(diagonal, off_diagonal)


def test_gershgorin_rows_randomized_against_exact_rational_oracle():
    rng = random.Random(0x6E525348)
    checked = 0
    while checked < 1500:
        diagonal = _from_bits(rng.getrandbits(64))
        values = [_from_bits(rng.getrandbits(64)) for _ in range(rng.randrange(0, 24))]
        if not math.isfinite(diagonal) or not all(math.isfinite(x) for x in values):
            continue
        _assert_row_enclosure(diagonal, values)
        checked += 1


def test_gershgorin_accumulation_expands_after_each_addition():
    # Repeated small terms exercise accumulation rather than a single sum.
    term = math.ulp(1.0)
    values = [term] * 4096
    exact_radius = sum((exact(x) for x in values), Fraction(0))
    candidate = 0.0
    for value in values:
        next_candidate = _upward_add(candidate, value)
        assert next_candidate is not None
        candidate = next_candidate
    assert exact(candidate) >= exact_radius
    _assert_row_enclosure(1.0, values)


def _candidate_global_bounds(
    rows: list[tuple[float, list[float]]],
) -> tuple[float, float] | None:
    return gershgorin_global(rows)


def _candidate_condition_upper(lower: float, upper: float) -> float | None:
    return condition_number_upper(lower, upper)


def _assert_global_bounds_and_condition(
    rows: list[tuple[float, list[float]]],
) -> None:
    exact_rows = []
    for diagonal, off_diagonal in rows:
        radius = sum((exact(abs(x)) for x in off_diagonal), Fraction(0))
        exact_rows.append((exact(diagonal) - radius, exact(diagonal) + radius))
    exact_lower = min(lower for lower, _ in exact_rows)
    exact_upper = max(upper for _, upper in exact_rows)

    candidate = _candidate_global_bounds(rows)
    if candidate is None:
        return
    lower, upper = candidate
    assert exact(lower) <= exact_lower
    assert exact(upper) >= exact_upper

    if exact_lower <= 0:
        # A nonpositive certified lower endpoint cannot establish SPD.
        return
    condition_upper = _candidate_condition_upper(lower, upper)
    if condition_upper is None:
        return
    exact_condition = exact_upper / exact_lower
    assert exact(condition_upper) >= exact_condition


def test_global_gershgorin_bounds_and_condition_enclose_exact_values():
    matrices = [
        [(4.0, [0.5]), (3.0, [0.25])],
        [(2.0, [0.125, 0.125]), (3.0, [0.25])],
        [(1.0, []), (2.0, []), (4.0, [])],
        [(1.0, [math.ulp(1.0)] * 8), (1.5, [math.ulp(1.0)] * 4)],
        [(8.0, [1.0, 0.5]), (7.0, [0.25, 0.25])],
    ]
    for rows in matrices:
        _assert_global_bounds_and_condition(rows)


def test_global_gershgorin_randomized_exact_condition_oracle():
    rng = random.Random(0xC0D1710)
    checked = 0
    while checked < 1200:
        rows = []
        for _ in range(rng.randrange(1, 9)):
            diagonal = rng.uniform(1.0, 1.0e6)
            off_diagonal = [
                rng.uniform(-0.01, 0.01) for _ in range(rng.randrange(0, 8))
            ]
            rows.append((diagonal, off_diagonal))
        _assert_global_bounds_and_condition(rows)
        checked += 1


def test_condition_upper_bound_abstains_when_division_overflows():
    largest = float.fromhex("0x1.fffffffffffffp+1023")
    assert _candidate_condition_upper(math.ulp(0.0), largest) is None
    assert _candidate_condition_upper(0.0, 1.0) is None
    assert _candidate_condition_upper(-1.0, 1.0) is None


def _exact_sparse_symmetry(
    n: int, entries: list[tuple[int, int, float]]
) -> bool:
    """Independent exact-value symmetry oracle; absent entries are exact zero."""
    matrix: dict[tuple[int, int], Fraction] = {}
    for row, col, value in entries:
        if not (0 <= row < n and 0 <= col < n) or not math.isfinite(value):
            raise ValueError("invalid sparse entry")
        key = (row, col)
        if key in matrix:
            raise ValueError("duplicate sparse coordinate")
        matrix[key] = exact(value)
    for (row, col), value in matrix.items():
        if value != matrix.get((col, row), Fraction(0)):
            return False
    return True


def test_sparse_symmetry_requires_exact_mirrored_values():
    assert _exact_sparse_symmetry(2, [(0, 0, 2.0), (1, 1, 3.0), (0, 1, 0.5), (1, 0, 0.5)])
    assert not _exact_sparse_symmetry(2, [(0, 0, 2.0), (1, 1, 3.0), (0, 1, 0.5)])
    assert not _exact_sparse_symmetry(
        2, [(0, 0, 2.0), (1, 1, 3.0), (0, 1, 0.5), (1, 0, math.nextafter(0.5, math.inf))]
    )
    # A stored signed zero and an omitted sparse zero are mathematically equal.
    assert _exact_sparse_symmetry(2, [(0, 0, 2.0), (1, 1, 3.0), (0, 1, -0.0)])


def test_sparse_symmetry_oracle_rejects_duplicate_coordinates_and_bad_indices():
    try:
        _exact_sparse_symmetry(2, [(0, 0, 1.0), (0, 0, 1.0)])
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate sparse coordinate was accepted")
    try:
        _exact_sparse_symmetry(2, [(0, 2, 1.0)])
    except ValueError:
        pass
    else:
        raise AssertionError("out-of-range sparse coordinate was accepted")


def test_sparse_symmetry_randomized_exact_mirror_construction():
    rng = random.Random(0x5A77E7)
    for _ in range(500):
        n = rng.randrange(1, 12)
        entries: list[tuple[int, int, float]] = []
        for row in range(n):
            entries.append((row, row, rng.uniform(-10.0, 10.0)))
        for row in range(n):
            for col in range(row + 1, n):
                if rng.random() < 0.2:
                    value = _from_bits(rng.getrandbits(64))
                    if not math.isfinite(value):
                        value = 0.0
                    entries.extend(((row, col, value), (col, row, value)))
        assert _exact_sparse_symmetry(n, entries)
        if n > 1:
            row, col, value = entries[-1]
            if row != col:
                perturbed = list(entries)
                perturbed[-1] = (row, col, math.nextafter(value, math.inf))
                assert not _exact_sparse_symmetry(n, perturbed)



def test_sparse_symmetry_is_order_independent_and_zero_canonical():
    entries = [
        (0, 0, 4.0),
        (1, 1, 5.0),
        (2, 2, 6.0),
        (0, 1, math.ulp(0.0)),
        (1, 0, math.ulp(0.0)),
        (1, 2, -0.0),
    ]
    assert _exact_sparse_symmetry(3, entries)
    assert _exact_sparse_symmetry(3, list(reversed(entries)))
    assert _exact_sparse_symmetry(
        3,
        [
            (2, 2, 6.0),
            (1, 2, 0.0),
            (1, 1, 5.0),
            (0, 1, math.ulp(0.0)),
            (0, 0, 4.0),
            (1, 0, math.ulp(0.0)),
        ],
    )


def test_sparse_symmetry_rejects_nonfinite_values_even_when_mirrored():
    for invalid in (math.nan, math.inf, -math.inf):
        try:
            _exact_sparse_symmetry(
                2, [(0, 0, 1.0), (1, 1, 1.0), (0, 1, invalid), (1, 0, invalid)]
            )
        except ValueError:
            pass
        else:
            raise AssertionError(f"non-finite sparse value was accepted: {invalid}")


def test_sparse_symmetry_detects_one_ulp_mirror_perturbation_at_extreme_scales():
    for value in (
        math.ulp(0.0),
        1.0,
        2.0**500,
        float.fromhex("0x1.fffffffffffffp+1023") / 2.0,
    ):
        perturbed = math.nextafter(value, math.inf)
        assert not _exact_sparse_symmetry(
            2, [(0, 0, 2.0), (1, 1, 3.0), (0, 1, value), (1, 0, perturbed)]
        )


def _primitive_candidate(operation: str, a: float, b: float) -> float | None:
    if operation == "add":
        return add_up(a, b)
    if operation == "add_down":
        return add_down(a, b)
    if operation == "sub":
        return sub_down(a, b)
    if operation == "mul_down":
        return mul_down(a, b)
    if operation == "mul_up":
        return mul_up(a, b)
    if operation == "div_down":
        return div_down(a, b)
    if operation == "div":
        return div_up(a, b)
    raise AssertionError(operation)


def test_shared_primitive_vectors_match_exact_rational_oracle():
    fixture_path = ROOT / "vectors/binary64-primitive-vectors.json"
    fixture = json.loads(fixture_path.read_text())
    assert fixture["schema"] == "cal-binary64-primitive-v1"

    for case in fixture["cases"]:
        a = _from_bits(int(case["a_bits"], 16))
        b = _from_bits(int(case["b_bits"], 16))
        actual = _primitive_candidate(case["op"], a, b)
        expected_bits = case["expected_bits"]
        if expected_bits is None:
            assert actual is None, case["id"]
            continue

        assert actual is not None, case["id"]
        actual_bits = struct.unpack(">Q", struct.pack(">d", actual))[0]
        assert actual_bits == int(expected_bits, 16), case["id"]

        exact_a, exact_b = exact(a), exact(b)
        if case["op"] == "add":
            target = exact_a + exact_b
            assert exact(actual) >= target, case["id"]
        elif case["op"] == "sub":
            target = exact_a - exact_b
            assert exact(actual) <= target, case["id"]
        else:
            target = exact_a / exact_b
            assert exact(actual) >= target, case["id"]


def test_random_one_sided_candidates_enclose_exact_results():
    rng = random.Random(0x0A71D0A7)
    checked = 0
    while checked < 2500:
        a = _from_bits(rng.getrandbits(64))
        b = _from_bits(rng.getrandbits(64))
        if not (math.isfinite(a) and math.isfinite(b)):
            continue

        exact_a, exact_b = exact(a), exact(b)
        for operation in ("add", "sub"):
            actual = _primitive_candidate(operation, a, b)
            if actual is None:
                continue
            target = exact_a + exact_b if operation == "add" else exact_a - exact_b
            if operation == "add":
                assert exact(actual) >= target, (operation, a.hex(), b.hex())
            else:
                assert exact(actual) <= target, (operation, a.hex(), b.hex())

        if a >= 0.0 and b > 0.0:
            actual = _primitive_candidate("div", a, b)
            if actual is not None:
                assert exact(actual) >= exact_a / exact_b, ("div", a.hex(), b.hex())
        checked += 1


def test_shared_global_gershgorin_fixtures_match_production_helpers():
    fixture = json.loads((ROOT / "vectors/gershgorin-global-vectors.json").read_text())
    assert fixture["schema"] == "cal-gershgorin-global-v1"
    for case in fixture["cases"]:
        rows = [
            (
                _from_bits(int(row["diagonal_bits"], 16)),
                [_from_bits(int(bits, 16)) for bits in row["off_diagonal_bits"]],
            )
            for row in case["rows"]
        ]
        actual = gershgorin_global(rows)
        if case["lower_bits"] is None:
            assert actual is None, case["id"]
            assert case["condition_upper_bits"] is None, case["id"]
            continue
        assert actual is not None, case["id"]
        lower, upper = actual
        assert struct.pack(">d", lower).hex() == case["lower_bits"], case["id"]
        assert struct.pack(">d", upper).hex() == case["upper_bits"], case["id"]
        condition = condition_number_upper(lower, upper)
        expected_condition = case["condition_upper_bits"]
        if expected_condition is None:
            assert condition is None, case["id"]
        else:
            assert condition is not None, case["id"]
            assert struct.pack(">d", condition).hex() == expected_condition, case["id"]


def test_production_global_and_condition_helpers_against_exact_rationals():
    rng = random.Random(0x6C0BA1)
    checked = 0
    while checked < 1200:
        rows = []
        for _ in range(rng.randrange(1, 9)):
            diagonal = rng.uniform(1.0, 1.0e6)
            off_diagonal = [
                rng.uniform(-0.01, 0.01) for _ in range(rng.randrange(0, 8))
            ]
            rows.append((diagonal, off_diagonal))
        exact_rows = []
        for diagonal, off_diagonal in rows:
            radius = sum((exact(abs(value)) for value in off_diagonal), Fraction(0))
            exact_rows.append((exact(diagonal) - radius, exact(diagonal) + radius))
        exact_lower = min(lo for lo, _ in exact_rows)
        exact_upper = max(hi for _, hi in exact_rows)
        enclosed = gershgorin_global(rows)
        assert enclosed is not None
        lower, upper = enclosed
        assert exact(lower) <= exact_lower
        assert exact(upper) >= exact_upper
        condition = condition_number_upper(lower, upper)
        assert condition is not None
        assert exact(condition) >= exact_upper / exact_lower
        checked += 1

def test_shared_interval_primitive_vectors_match_exact_rational_oracle():
    fixture = json.loads(
        (ROOT / "vectors/binary64-interval-primitive-vectors.json").read_text()
    )
    assert fixture["schema"] == "cal-binary64-interval-primitive-v1"
    for case in fixture["cases"]:
        a = _from_bits(int(case["a_bits"], 16))
        b = _from_bits(int(case["b_bits"], 16))
        actual = _primitive_candidate(case["op"], a, b)
        expected = case["expected_bits"]
        if expected is None:
            assert actual is None, case["id"]
            continue
        assert actual is not None, case["id"]
        assert struct.pack(">d", actual).hex() == expected, case["id"]
        x, y = exact(a), exact(b)
        if case["op"] in ("mul_down", "div_down", "add_down"):
            target = x * y if case["op"] == "mul_down" else (
                x / y if case["op"] == "div_down" else x + y
            )
            assert exact(actual) <= target, case["id"]
        else:
            assert exact(actual) >= x * y, case["id"]


def test_random_interval_primitives_enclose_exact_rationals():
    rng = random.Random(0x1A7E2A1)
    checked = 0
    while checked < 2500:
        a = _from_bits(rng.getrandbits(64))
        b = _from_bits(rng.getrandbits(64))
        if not (math.isfinite(a) and math.isfinite(b)):
            continue
        x, y = exact(a), exact(b)
        for operation in ("add_down", "mul_down", "mul_up"):
            actual = _primitive_candidate(operation, a, b)
            if actual is None:
                continue
            target = x + y if operation == "add_down" else x * y
            if operation.endswith("down"):
                assert exact(actual) <= target, (operation, a.hex(), b.hex())
            else:
                assert exact(actual) >= target, (operation, a.hex(), b.hex())
        if a >= 0.0 and b > 0.0:
            actual = _primitive_candidate("div_down", a, b)
            if actual is not None:
                assert exact(actual) <= x / y, ("div_down", a.hex(), b.hex())
        checked += 1

