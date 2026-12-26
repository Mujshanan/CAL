"""Provenance-preserving rational control-net sampling for Stage 2."""
from __future__ import annotations

import random
from fractions import Fraction
from typing import Sequence

from experiments.ffd_bivariate_sdp.exact_verifier import (
    determinant_polynomial,
    poly_evaluate,
)

Q = Fraction
GRID_1D = (Q(0), Q(1, 2), Q(1))
GRID = tuple((x, y) for x in GRID_1D for y in GRID_1D)
EPS_FOLD = Q(1, 100)
SIGMA_NEAR_IDENTITY = (Q(1, 10), Q(3, 10), Q(1, 2))
SIGMA_NEAR_FOLD = (Q(1, 10), Q(1, 5), Q(2, 5), Q(4, 5), Q(8, 5))
PERTURBATION_DENOMINATOR_BOUND = 20


def sample_control_net(
    seed: int,
    sigma: Fraction,
    *,
    denominator_bound: int = PERTURBATION_DENOMINATOR_BOUND,
) -> tuple[tuple[tuple[Fraction, Fraction], ...], ...]:
    """Independent discrete-uniform rational perturbations of the identity net."""
    rng = random.Random(seed)
    return tuple(
        tuple(
            (
                Q(i, 2) + Q(rng.randint(-denominator_bound, denominator_bound),
                            denominator_bound) * Q(sigma),
                Q(j, 2) + Q(rng.randint(-denominator_bound, denominator_bound),
                            denominator_bound) * Q(sigma),
            )
            for j in range(3)
        )
        for i in range(3)
    )


def grid_determinant_values(net):
    determinant = determinant_polynomial(net)
    values = tuple(poly_evaluate(determinant, x, y) for x, y in GRID)
    return determinant, values


def _provenance(
    *,
    regime: str,
    sigma: Fraction,
    seed: int,
    attempt: int,
    net,
    denominator_bound: int,
) -> dict[str, object]:
    max_entry_denominator = max(
        coordinate.denominator
        for row in net
        for point in row
        for coordinate in point
    )
    return {
        "regime": regime,
        "rng_type": "random.Random (Mersenne Twister)",
        "seed": seed,
        "distribution": (
            "independent discrete-uniform integer k in [-D,D]; "
            "each coordinate is base_coordinate + sigma*k/D"
        ),
        "sigma": str(sigma),
        "denominator_bound": max_entry_denominator,
        "perturbation_denominator_bound": denominator_bound,
        "attempt_index": attempt,
        "grid": [str(value) for value in GRID_1D],
        "grid_det_filter": "exact min over the 3x3 rational grid; search filter only",
    }


def generate_near_identity_samples(
    *,
    seed_base: int = 20_261_226,
    samples_per_sigma: int = 3,
    max_attempts: int = 1000,
    denominator_bound: int = PERTURBATION_DENOMINATOR_BOUND,
):
    if samples_per_sigma <= 0 or max_attempts <= 0:
        raise ValueError("sample and attempt counts must be positive")
    samples = []
    for sigma in SIGMA_NEAR_IDENTITY:
        accepted = 0
        for attempt in range(max_attempts):
            seed = seed_base + int(sigma * 100_000) + attempt
            net = sample_control_net(
                seed, sigma, denominator_bound=denominator_bound
            )
            determinant, values = grid_determinant_values(net)
            minimum = min(values)
            if minimum > 0:
                samples.append({
                    "net": net,
                    "determinant": determinant,
                    "grid_det_values": values,
                    "grid_det_min": minimum,
                    "provenance": _provenance(
                        regime="near_identity",
                        sigma=sigma,
                        seed=seed,
                        attempt=attempt,
                        net=net,
                        denominator_bound=denominator_bound,
                    ),
                })
                accepted += 1
                if accepted == samples_per_sigma:
                    break
        if accepted != samples_per_sigma:
            raise RuntimeError(
                f"near_identity sampling exhausted at sigma={sigma}: "
                f"{accepted}/{samples_per_sigma} accepted"
            )
    return samples


def generate_near_fold_sample(
    *,
    seed_base: int = 20_261_226,
    eps_fold: Fraction = EPS_FOLD,
    max_attempts_per_sigma: int = 1000,
    denominator_bound: int = PERTURBATION_DENOMINATOR_BOUND,
):
    if eps_fold <= 0 or max_attempts_per_sigma <= 0:
        raise ValueError("eps_fold and attempt count must be positive")
    for sigma in SIGMA_NEAR_FOLD:
        for attempt in range(max_attempts_per_sigma):
            seed = seed_base + int(sigma * 100_000) + attempt
            net = sample_control_net(
                seed, sigma, denominator_bound=denominator_bound
            )
            determinant, values = grid_determinant_values(net)
            minimum = min(values)
            if 0 < minimum <= eps_fold:
                return {
                    "net": net,
                    "determinant": determinant,
                    "grid_det_values": values,
                    "grid_det_min": minimum,
                    "provenance": _provenance(
                        regime="near_fold",
                        sigma=sigma,
                        seed=seed,
                        attempt=attempt,
                        net=net,
                        denominator_bound=denominator_bound,
                    ),
                }
    raise RuntimeError(
        "near_fold sampling exhausted without 0 < grid_det_min <= eps_fold"
    )
