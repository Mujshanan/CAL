import json
from pathlib import Path

import pytest

from cal.cbc import (
    ClaimContract, ClaimMode, Decision, EvidenceStrength, StatisticalEvidence,
    decide_state_claim, decide_universal_guarantee, deterministic_promotion_allowed,
    require_deterministic_strength,
)


VECTORS = json.loads((Path(__file__).parent / "vectors" / "cbc_decisions.json").read_text())


@pytest.mark.parametrize("case", VECTORS["state_claims"], ids=lambda c: c["id"])
def test_state_claim_vectors(case):
    assert decide_state_claim(case["compatible_states"]) == Decision(case["expected"])


@pytest.mark.parametrize("case", VECTORS["universal_guarantees"], ids=lambda c: c["id"])
def test_universal_guarantee_vectors(case):
    assert decide_universal_guarantee(
        in_envelope=case["in_envelope"],
        proof_verified=case["proof_verified"],
        counterexample_verified=case["counterexample_verified"],
    ) == Decision(case["expected"])


def test_contract_requires_complete_scope_binding():
    ClaimContract("C-1", "v1", "E-1", "e1", "owner", ClaimMode.STATE)
    with pytest.raises(ValueError, match="ENVELOPE_ID"):
        ClaimContract("C-1", "v1", " ", "e1", "owner", ClaimMode.STATE)


def test_statistical_calibration_is_not_deterministic_proof():
    evidence = StatisticalEvidence(0.95, "declared population", ("exchangeability",), "cal-v3")
    assert evidence.calibration_level == 0.95
    assert not deterministic_promotion_allowed(EvidenceStrength.STATISTICAL_CALIBRATION)
    with pytest.raises(ValueError, match="NOT_DETERMINISTIC"):
        require_deterministic_strength(EvidenceStrength.STATISTICAL_CALIBRATION)


def test_validated_numerical_bound_can_enter_deterministic_path():
    assert deterministic_promotion_allowed(EvidenceStrength.VALIDATED_NUMERICAL_BOUND)


def test_empirical_observation_cannot_be_silently_promoted():
    assert not deterministic_promotion_allowed(EvidenceStrength.EMPIRICAL_OBSERVATION)
