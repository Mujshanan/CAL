"""Illustrative fail-closed pre-screen for a simply supported beam under UDL.

This is a workflow example, not a complete structural design-code check.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping


@dataclass(frozen=True)
class BeamCase:
    span_m: float
    udl_kn_per_m: float
    m_cap_knm: float
    v_cap_kn: float
    defl_lim_mm: float
    ei_knm2: float


@dataclass(frozen=True)
class ScreeningEvidence:
    """Predictions and validated error bounds; IDs are trace labels, not authentication."""

    predicted_utilization: Mapping[str, float]
    absolute_error_bound: Mapping[str, float]
    model_id: str
    validation_id: str


_REQUIRED = frozenset({"M", "V", "deflection"})


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_case(case: BeamCase) -> tuple[bool, str | None]:
    values = (
        case.span_m, case.udl_kn_per_m, case.m_cap_knm,
        case.v_cap_kn, case.defl_lim_mm, case.ei_knm2,
    )
    if not all(_finite_number(value) for value in values):
        return False, "non_finite_input"
    if case.span_m <= 0 or case.m_cap_knm <= 0 or case.v_cap_kn <= 0:
        return False, "non_positive_geometry_or_capacity"
    if case.defl_lim_mm <= 0 or case.ei_knm2 <= 0:
        return False, "non_positive_serviceability_or_stiffness_input"
    return True, None


def exact_beam_utilization(case: BeamCase) -> dict[str, float]:
    """Closed-form elastic response for a prismatic simply supported beam + UDL."""
    w = abs(case.udl_kn_per_m)
    length = case.span_m
    moment = w * length**2 / 8.0
    shear = w * length / 2.0
    deflection_mm = 5.0 * w * length**4 / (384.0 * case.ei_knm2) * 1000.0
    return {
        "M": moment / case.m_cap_knm,
        "V": shear / case.v_cap_kn,
        "deflection": deflection_mm / case.defl_lim_mm,
    }


def _valid_screening_evidence(evidence: ScreeningEvidence | None) -> bool:
    if evidence is None:
        return False
    if not isinstance(evidence.model_id, str) or not evidence.model_id.strip():
        return False
    if not isinstance(evidence.validation_id, str) or not evidence.validation_id.strip():
        return False
    if set(evidence.predicted_utilization) != _REQUIRED:
        return False
    if set(evidence.absolute_error_bound) != _REQUIRED:
        return False
    for quantity in _REQUIRED:
        prediction = evidence.predicted_utilization[quantity]
        error_bound = evidence.absolute_error_bound[quantity]
        if not _finite_number(prediction) or not _finite_number(error_bound):
            return False
        if prediction < 0.0 or error_bound < 0.0:
            return False
    return True


def evaluate_candidate(
    case: BeamCase,
    *,
    screening_evidence: ScreeningEvidence | None = None,
    screen_limit: float = 0.80,
    final_candidate: bool = False,
) -> dict[str, object]:
    """Return ABSTAIN, SCREEN_OK, PASS, or FAIL_BOUNDS.

    SCREEN_OK is preliminary only. Every final candidate is evaluated exactly.
    Missing or invalid screening evidence routes to the exact calculation. The caller
    must independently authenticate the evidence provenance and confirm that its
    validation envelope covers this case; the IDs below do not prove either fact.
    """
    valid, reason = validate_case(case)
    if not valid:
        return {"verdict": "ABSTAIN", "reason": reason}
    if not _finite_number(screen_limit) or not 0.0 < screen_limit < 1.0:
        return {"verdict": "ABSTAIN", "reason": "invalid_screen_limit"}

    if not final_candidate and _valid_screening_evidence(screening_evidence):
        assert screening_evidence is not None
        upper = {
            quantity: screening_evidence.predicted_utilization[quantity]
            + screening_evidence.absolute_error_bound[quantity]
            for quantity in _REQUIRED
        }
        if max(upper.values()) <= screen_limit:
            return {
                "verdict": "SCREEN_OK",
                "source": "validated_prescreen",
                "upper_utilization": upper,
                "model_id": screening_evidence.model_id,
                "validation_id": screening_evidence.validation_id,
                "exact_check_required_before_final_design": True,
            }

    exact = exact_beam_utilization(case)
    passed = max(exact.values()) <= 1.0
    return {
        "verdict": "PASS" if passed else "FAIL_BOUNDS",
        "source": "closed_form_exact_for_stated_beam_case",
        "utilization": exact,
    }
