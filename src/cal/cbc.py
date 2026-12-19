"""Claim-Bounded Certification (CBC) reference decision semantics.

This module is intentionally small and pure. It decides only the declared claim
contract; it does not establish the truth of evidence or validate its provenance.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Iterable


class Decision(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    ABSTAIN = "ABSTAIN"
    OUT_OF_ENVELOPE = "OUT_OF_ENVELOPE"
    INVALID_EVIDENCE = "INVALID_EVIDENCE"


class ClaimMode(StrEnum):
    STATE = "state"
    UNIVERSAL = "universal"


class EvidenceStrength(StrEnum):
    DETERMINISTIC_PROOF = "deterministic_proof"
    VALIDATED_NUMERICAL_BOUND = "validated_numerical_bound"
    STATISTICAL_CALIBRATION = "statistical_calibration"
    EMPIRICAL_OBSERVATION = "empirical_observation"


@dataclass(frozen=True, slots=True)
class ClaimContract:
    claim_id: str
    claim_version: str
    envelope_id: str
    evidence_version: str
    owner: str
    mode: ClaimMode

    def __post_init__(self) -> None:
        for field in ("claim_id", "claim_version", "envelope_id", "evidence_version", "owner"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field.upper()}_REQUIRED")
        if not isinstance(self.mode, ClaimMode):
            raise TypeError("CLAIM_MODE_INVALID")


@dataclass(frozen=True, slots=True)
class StatisticalEvidence:
    calibration_level: float
    population: str
    assumptions: tuple[str, ...]
    calibration_data_version: str

    def __post_init__(self) -> None:
        if isinstance(self.calibration_level, bool) or not isinstance(self.calibration_level, (int, float)):
            raise TypeError("CALIBRATION_LEVEL_INVALID")
        if not 0.0 < self.calibration_level <= 1.0:
            raise ValueError("CALIBRATION_LEVEL_OUT_OF_RANGE")
        if not self.population.strip() or not self.calibration_data_version.strip():
            raise ValueError("CALIBRATION_SCOPE_REQUIRED")


def decide_state_claim(compatible_states: Iterable[bool]) -> Decision:
    """Decide a predicate over a nonempty set of evidence-compatible states."""
    states = tuple(compatible_states)
    if not states:
        return Decision.INVALID_EVIDENCE
    if all(states):
        return Decision.PASS
    if not any(states):
        return Decision.FAIL
    return Decision.ABSTAIN


def decide_universal_guarantee(
    *,
    in_envelope: bool,
    proof_verified: bool,
    counterexample_verified: bool,
) -> Decision:
    """Decide a universal guarantee using proof or a verified in-envelope witness."""
    if not in_envelope:
        return Decision.OUT_OF_ENVELOPE
    if proof_verified and counterexample_verified:
        # Contradictory independently asserted proof/witness: evidence is not coherent.
        return Decision.INVALID_EVIDENCE
    if proof_verified:
        return Decision.PASS
    if counterexample_verified:
        return Decision.FAIL
    return Decision.ABSTAIN


def deterministic_promotion_allowed(strength: EvidenceStrength) -> bool:
    """Only proof/bound evidence may enter a deterministic certification path."""
    return strength in {
        EvidenceStrength.DETERMINISTIC_PROOF,
        EvidenceStrength.VALIDATED_NUMERICAL_BOUND,
    }


def require_deterministic_strength(strength: EvidenceStrength) -> None:
    if not deterministic_promotion_allowed(strength):
        raise ValueError("STATISTICAL_OR_EMPIRICAL_EVIDENCE_NOT_DETERMINISTIC_CERTIFICATE")
