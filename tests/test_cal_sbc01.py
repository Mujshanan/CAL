from decimal import Decimal

import pytest

from cal.contracts import Verdict
from cal.sbc01 import (
    AssumptionsRef, BoundRef, CheckName, CheckOutcome,
    EvidenceValidation, FESpaceRef, ParameterDomainRef, ReasonCode,
    SBCPremises, SensitivityCertificateScope, SensitivityEvidence,
    StateRef, TheoremRef, TransitionContext, TransitionRef,
    ValidationResult, evaluate_sbc01, resolve_sbc01_verdict, REQUIRED_CHECKS,
)
from cal.verdict import CheckStatus


def fixture():
    source = StateRef.from_value({"revision": "r1"})
    target = StateRef.from_value({"revision": "r2"})
    transition = TransitionRef.from_value({"kind": "geometry-update", "id": "t1"})
    domain = ParameterDomainRef.from_value({"width": [10, 12]})
    fe_space = FESpaceRef.from_value({"family": "P1", "mesh": "m1"})
    assumptions = AssumptionsRef.from_value({"coercivity": "alpha>0"})
    theorem = TheoremRef.from_value({"name": "moving-space-sensitivity", "version": 1})
    bound = BoundRef.from_value({"name": "sensitivity-error-bound", "version": 1})
    scope = SensitivityCertificateScope(
        source, target, transition, domain, fe_space, assumptions, theorem, bound
    )
    context = TransitionContext(
        source, source, target, transition, domain, fe_space, assumptions
    )
    evidence = SensitivityEvidence(scope, Decimal("0.01"), Decimal("0.002"))
    validation = EvidenceValidation(
        *([ValidationResult.VALID] * 4),
        validated_source_state=source,
        validated_target_state=target,
        validated_transition=transition,
        validated_theorem=theorem,
        validated_bound=bound,
        provenance_certificate_hash=evidence.certificate_hash,
    )
    premises = SBCPremises(Decimal("0.02"), Decimal("0.005"), Decimal("0.5"))
    return premises, context, evidence, validation


def evaluate(*, available_margin=Decimal("0.02"), **overrides):
    premises, context, evidence, validation = fixture()
    return evaluate_sbc01(
        overrides.get("premises", premises),
        overrides.get("context", context),
        overrides.get("evidence", evidence),
        overrides.get("validation", validation),
        available_margin=available_margin,
    )


def test_all_mandatory_checks_are_generated_and_pass():
    outcomes = evaluate()
    assert set(outcomes) == REQUIRED_CHECKS
    assert len(outcomes) == len(CheckName)
    assert all(item.status is CheckStatus.OK for item in outcomes.values())
    assert resolve_sbc01_verdict(outcomes) is Verdict.PASS


def test_stale_state_is_fail():
    premises, context, evidence, validation = fixture()
    stale = StateRef.from_value({"revision": "r0"})
    context = TransitionContext(
        stale, stale, context.proposed_target_state, context.transition,
        context.parameter_domain, context.fe_space, context.assumptions,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.CURRENT_STATE].reason is ReasonCode.STALE_SOURCE_STATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_abstain_precedes_fail():
    _, _, evidence, _ = fixture()
    validation = EvidenceValidation(
        ValidationResult.VALID, ValidationResult.UNAVAILABLE,
        ValidationResult.VALID, ValidationResult.VALID,
        validated_source_state=evidence.scope.source_state,
        validated_target_state=evidence.scope.target_state,
        validated_transition=evidence.scope.transition,
        validated_theorem=evidence.scope.theorem,
        validated_bound=evidence.scope.bound,
        provenance_certificate_hash=evidence.certificate_hash,
    )
    outcomes = evaluate(validation=validation, available_margin=Decimal("0.001"))
    assert outcomes[CheckName.THEOREM_ARTIFACT].status is CheckStatus.INDETERMINATE
    assert outcomes[CheckName.PREDICTION_MARGIN].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN


def test_insufficient_residual_margin_fails():
    outcomes = evaluate(available_margin=Decimal("0.008"))
    assert outcomes[CheckName.PREDICTION_MARGIN].reason is ReasonCode.INSUFFICIENT_MARGIN
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_missing_margin_abstains():
    outcomes = evaluate(available_margin=None)
    assert outcomes[CheckName.PREDICTION_MARGIN].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN


def test_incomplete_or_extra_check_set_abstains():
    outcomes = evaluate()
    incomplete = dict(outcomes)
    incomplete.pop(CheckName.PROVENANCE)
    assert resolve_sbc01_verdict(incomplete) is Verdict.ABSTAIN
    extra = dict(outcomes)
    extra["unexpected"] = CheckOutcome.ok()
    assert resolve_sbc01_verdict(extra) is Verdict.ABSTAIN


def test_invalid_validation_is_violation():
    _, _, evidence, _ = fixture()
    validation = EvidenceValidation(
        ValidationResult.INVALID, ValidationResult.VALID,
        ValidationResult.VALID, ValidationResult.VALID,
        validated_source_state=evidence.scope.source_state,
        validated_target_state=evidence.scope.target_state,
        validated_transition=evidence.scope.transition,
        validated_theorem=evidence.scope.theorem,
        validated_bound=evidence.scope.bound,
        provenance_certificate_hash=evidence.certificate_hash,
    )
    outcomes = evaluate(validation=validation)
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_identity_hashes_are_domain_separated_and_typed():
    value = {"id": "same"}
    state = StateRef.from_value(value)
    transition = TransitionRef.from_value(value)
    assert state.digest != transition.digest
    with pytest.raises(TypeError):
        StateRef("not-a-digest")


def test_certificate_hash_binds_version_and_numeric_claims():
    _, _, evidence, _ = fixture()
    changed = SensitivityEvidence(
        evidence.scope, Decimal("0.011"), evidence.nonlinear_remainder_bound
    )
    assert evidence.certificate_hash != changed.certificate_hash


def test_negative_numeric_evidence_abstains():
    _, _, evidence, _ = fixture()
    bad = SensitivityEvidence(evidence.scope, Decimal("-0.1"), Decimal("0"))
    outcomes = evaluate(evidence=bad)
    assert outcomes[CheckName.SENSITIVITY_ERROR].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN



def test_theorem_validation_must_bind_exact_theorem_reference():
    premises, context, evidence, validation = fixture()
    wrong = TheoremRef.from_value({"name": "different-theorem"})
    validation = EvidenceValidation(
        validation.astt_transition, validation.theorem_artifact,
        validation.bound_artifact, validation.provenance,
        validated_source_state=validation.validated_source_state,
        validated_target_state=validation.validated_target_state,
        validated_transition=validation.validated_transition,
        validated_theorem=wrong,
        validated_bound=validation.validated_bound,
        provenance_certificate_hash=evidence.certificate_hash,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.THEOREM_BINDING].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_missing_provenance_binding_abstains():
    premises, context, evidence, validation = fixture()
    validation = EvidenceValidation(
        validation.astt_transition, validation.theorem_artifact,
        validation.bound_artifact, validation.provenance,
        validated_source_state=validation.validated_source_state,
        validated_target_state=validation.validated_target_state,
        validated_transition=validation.validated_transition,
        validated_theorem=validation.validated_theorem,
        validated_bound=validation.validated_bound,
        provenance_certificate_hash=None,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.PROVENANCE_BINDING].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN


def test_scope_rejects_wrong_identity_types_and_boolean_version():
    _, _, evidence, _ = fixture()
    scope = evidence.scope
    with pytest.raises(TypeError):
        SensitivityCertificateScope(
            scope.source_state, scope.target_state, scope.transition,
            scope.parameter_domain, scope.fe_space, "not-assumptions",
            scope.theorem, scope.bound,
        )
    with pytest.raises(ValueError):
        SensitivityCertificateScope(
            scope.source_state, scope.target_state, scope.transition,
            scope.parameter_domain, scope.fe_space, scope.assumptions,
            scope.theorem, scope.bound, True,
        )


def test_validation_rejects_untyped_status_and_identity_binding():
    _, _, evidence, validation = fixture()
    with pytest.raises(TypeError):
        EvidenceValidation(
            "VALID", validation.theorem_artifact, validation.bound_artifact,
            validation.provenance,
        )
    with pytest.raises(TypeError):
        EvidenceValidation(
            validation.astt_transition, validation.theorem_artifact,
            validation.bound_artifact, validation.provenance,
            validated_theorem="wrong-type",
        )


def test_check_outcome_rejects_untyped_status_and_reason():
    with pytest.raises(TypeError):
        CheckOutcome("OK")
    with pytest.raises(TypeError):
        CheckOutcome(CheckStatus.VIOLATED, "NOT_A_REASON")


def test_sensitivity_evidence_requires_decimal_claims():
    _, _, evidence, _ = fixture()
    with pytest.raises(TypeError):
        SensitivityEvidence(evidence.scope, 0.01, Decimal("0.002"))
