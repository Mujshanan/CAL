"""Domain-independent quantity admissibility gate.

The gate evaluates externally supplied error witnesses. It never invokes a
reference solver and never treats a producer's success flag as evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math


@dataclass(frozen=True)
class QuantityWitness:
    quantity: str
    predicted_value: float
    abs_error: float
    allowable_bound: float
    unit: str = ""
    evidence_id: str = ""


@dataclass(frozen=True)
class QuantityAdmissibilityRequest:
    step_id: str
    required_quantities: tuple[str, ...]
    witnesses: tuple[QuantityWitness, ...]


@dataclass(frozen=True)
class QuantityGateVerdict:
    verdict: str
    normalized_errors: dict[str, float] = field(default_factory=dict)
    failed_quantities: tuple[str, ...] = ()
    missing_quantities: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


def evaluate_quantity_gate(
    request: QuantityAdmissibilityRequest,
) -> QuantityGateVerdict:
    """Return PASS, FAIL_BOUNDS, or ABSTAIN using fail-closed semantics.

    ABSTAIN is returned for missing, duplicate, malformed, or non-finite
    evidence. A valid witness must carry a finite nonnegative absolute error
    and a finite strictly positive allowable bound.
    """
    required = tuple(request.required_quantities)
    if not request.step_id or not required:
        return QuantityGateVerdict("ABSTAIN", reasons=("empty_step_or_requirements",))
    if len(set(required)) != len(required) or any(not q for q in required):
        return QuantityGateVerdict("ABSTAIN", reasons=("invalid_required_quantities",))

    by_quantity: dict[str, QuantityWitness] = {}
    duplicates: set[str] = set()
    for witness in request.witnesses:
        if witness.quantity in by_quantity:
            duplicates.add(witness.quantity)
        else:
            by_quantity[witness.quantity] = witness

    missing = tuple(q for q in required if q not in by_quantity)
    if missing or duplicates:
        return QuantityGateVerdict(
            "ABSTAIN",
            missing_quantities=missing,
            reasons=(("duplicate_witnesses",) if duplicates else ())
            + (("missing_witnesses",) if missing else ()),
        )

    normalized: dict[str, float] = {}
    invalid: list[str] = []
    failed: list[str] = []
    for quantity in required:
        witness = by_quantity[quantity]
        numbers = (
            witness.predicted_value,
            witness.abs_error,
            witness.allowable_bound,
        )
        try:
            predicted_value, abs_error, allowable_bound = (float(value) for value in numbers)
        except (TypeError, ValueError, OverflowError):
            invalid.append(quantity)
            continue
        if (
            not all(math.isfinite(value) for value in (predicted_value, abs_error, allowable_bound))
            or abs_error < 0.0
            or allowable_bound <= 0.0
            or not witness.evidence_id
        ):
            invalid.append(quantity)
            continue
        ratio = abs_error / allowable_bound
        normalized[quantity] = ratio
        if ratio > 1.0:
            failed.append(quantity)

    if invalid:
        return QuantityGateVerdict(
            "ABSTAIN",
            normalized_errors=normalized,
            failed_quantities=tuple(failed),
            reasons=("invalid_or_unproven_witness",),
        )
    if failed:
        return QuantityGateVerdict(
            "FAIL_BOUNDS",
            normalized_errors=normalized,
            failed_quantities=tuple(failed),
        )
    return QuantityGateVerdict("PASS", normalized_errors=normalized)
