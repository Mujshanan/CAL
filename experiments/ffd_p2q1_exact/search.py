"""Reproducible exact bounded search for Bernstein-nonnegative (2,1) determinants.

This is a discovery/filtering experiment only. It does not solve the primal SDP
or certify membership in the truncated quadratic module.
"""
from __future__ import annotations

import random
from fractions import Fraction as F

from .exact import bernstein_31, determinant

EXPONENTS = tuple((i, j) for i in range(3) for j in range(2))


def run_search(seed: int = 20261226, trials: int = 10_000) -> dict[str, object]:
    rng = random.Random(seed)
    seen: set[tuple[tuple[tuple[int, int], F], ...]] = set()
    admissible = 0
    boundary = 0
    first_boundary = None

    for _ in range(trials):
        p_values = [rng.randint(-2, 2) for _ in EXPONENTS]
        q_values = [rng.randint(-2, 2) for _ in EXPONENTS]
        p = {e: F(c) for e, c in zip(EXPONENTS, p_values) if c}
        q = {e: F(c) for e, c in zip(EXPONENTS, q_values) if c}
        f = determinant(p, q)
        coefficients = bernstein_31(f)
        if min(coefficients) < 0:
            continue

        key = tuple(sorted(f.items()))
        if key in seen:
            continue
        seen.add(key)
        admissible += 1

        if min(coefficients) == 0:
            boundary += 1
            if first_boundary is None:
                first_boundary = {
                    "P": p,
                    "Q": q,
                    "determinant": f,
                    "bernstein": coefficients,
                }

    return {
        "seed": seed,
        "trials": trials,
        "coefficient_range": (-2, 2),
        "distinct_bernstein_nonnegative_determinants": admissible,
        "distinct_boundary_determinants": boundary,
        "first_boundary_sample": first_boundary,
        "membership_status": "NOT_TESTED",
    }


if __name__ == "__main__":
    print(run_search())
