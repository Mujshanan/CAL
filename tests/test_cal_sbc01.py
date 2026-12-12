from datetime import datetime, timezone
from decimal import Decimal

import pytest

from cal.contracts import Verdict
from cal.sbc01 import (
    ASTTTransitionRequest, ASTTTransitionValidationReport, AssumptionsRef,
    BoundRef, CheckName, CheckOutcome,
    EvidenceValidation, FESpaceRef, ParameterDomainRef, ReasonCode,
    SBCPremises, SensitivityCertificateScope, SensitivityEvidence,
    StateRef, TheoremRef, TransitionContext, TransitionRef,
    ValidationResult, ValidatorRole, attest_astt_transition, create_validator_attestations,
    verify_validator_attestations, evaluate_sbc01, resolve_sbc01_verdict, REQUIRED_CHECKS,
)
from cal.anchoring import Ed25519Signer
from cal.verdict import CheckStatus


TEST_NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def authorization_from_trust(trusted_keys):
    return {
        role: {
            validator_id: frozenset(keys)
            for validator_id, keys in trusted_keys.items()
        }
        for role in ValidatorRole
    }


def build_validation(evidence, results=None, subject_overrides=None,
                     certificate_hash_overrides=None, *, signer=None,
                     validator_id="astt-service", policy_version="policy-v1",
                     issued_at="2026-12-12T11:00:00Z",
                     expires_at="2026-12-12T13:00:00Z",
                     trusted_keys=None, policies=None, now=TEST_NOW):
    signer = signer or Ed25519Signer.generate()
    attestations = create_validator_attestations(
        evidence,
        signer=signer,
        validator_id=validator_id,
        policy_version=policy_version,
        issued_at=issued_at,
        expires_at=expires_at,
        results=results,
        subject_overrides=subject_overrides,
        certificate_hash_overrides=certificate_hash_overrides,
    )
    trusted_keys = trusted_keys or {validator_id: {signer.key_id: signer.public_key_bytes}}
    policies = policies or {role: policy_version for role in ValidatorRole}
    return verify_validator_attestations(
        evidence, attestations,
        trusted_validator_keys=trusted_keys,
        authorized_validator_keys=authorization_from_trust(trusted_keys),
        expected_policy_versions=policies,
        now=now,
    ), signer, trusted_keys, policies, attestations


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
    validation, signer, trusted_keys, policies, attestations = build_validation(evidence)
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
    validation, *_ = build_validation(
        evidence, results={ValidatorRole.THEOREM_ARTIFACT: ValidationResult.UNAVAILABLE}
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
    validation, *_ = build_validation(
        evidence, results={ValidatorRole.ASTT_TRANSITION: ValidationResult.INVALID}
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
    premises, context, evidence, _ = fixture()
    wrong = TheoremRef.from_value({"name": "different-theorem"})
    validation, *_ = build_validation(
        evidence, subject_overrides={ValidatorRole.THEOREM_ARTIFACT: wrong.digest.value}
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.THEOREM_ARTIFACT].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_missing_provenance_attestation_abstains():
    premises, context, evidence, _ = fixture()
    _, _, trusted, policies, attestations = build_validation(evidence)
    checked = verify_validator_attestations(
        evidence,
        [item for item in attestations if item.role is not ValidatorRole.PROVENANCE],
        trusted_validator_keys=trusted,
        authorized_validator_keys=authorization_from_trust(trusted),
        expected_policy_versions=policies,
        now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.PROVENANCE].status is CheckStatus.INDETERMINATE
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



def test_raw_validation_flags_cannot_be_used_by_evaluator():
    premises, context, evidence, _ = fixture()
    forged = EvidenceValidation(
        *([ValidationResult.VALID] * 4),
        validated_source_state=evidence.scope.source_state,
        validated_target_state=evidence.scope.target_state,
        validated_transition=evidence.scope.transition,
        validated_theorem=evidence.scope.theorem,
        validated_bound=evidence.scope.bound,
        provenance_certificate_hash=evidence.certificate_hash,
    )
    with pytest.raises(TypeError, match="validator-attested"):
        evaluate_sbc01(
            premises, context, evidence, forged, available_margin=Decimal("0.02")
        )


def test_signed_validator_attestations_pass():
    assert resolve_sbc01_verdict(evaluate()) is Verdict.PASS


def test_signature_tampering_fails_closed():
    premises, context, evidence, validation = fixture()
    _, _, trusted, policies, attestations = build_validation(evidence)
    first = attestations[0]
    tampered = type(first)(
        first.schema_version, first.role, first.validator_id, first.key_id,
        first.policy_version, first.subject_digest, first.certificate_hash,
        first.result, first.issued_at, first.expires_at, "AAAA",
    )
    changed = (tampered, *attestations[1:])
    checked = verify_validator_attestations(
        evidence, changed, trusted_validator_keys=trusted,
        authorized_validator_keys=authorization_from_trust(trusted),
        expected_policy_versions=policies, now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_wrong_issuer_key_is_rejected():
    premises, context, evidence, _ = fixture()
    trusted_signer = Ed25519Signer.generate()
    other_signer = Ed25519Signer.generate()
    attestations = create_validator_attestations(
        evidence, signer=other_signer, validator_id="claimed-validator",
        policy_version="policy-v1", issued_at="2026-12-12T11:00:00Z",
        expires_at="2026-12-12T13:00:00Z",
    )
    checked = verify_validator_attestations(
        evidence, attestations,
        trusted_validator_keys={"trusted-validator": {
            trusted_signer.key_id: trusted_signer.public_key_bytes
        }},
        authorized_validator_keys=authorization_from_trust({"trusted-validator": {
            trusted_signer.key_id: trusted_signer.public_key_bytes
        }}),
        expected_policy_versions={role: "policy-v1" for role in ValidatorRole},
        now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN


def test_expired_attestation_is_unavailable_and_abstains():
    premises, context, evidence, _ = fixture()
    validation, *_ = build_validation(
        evidence, issued_at="2026-12-12T09:00:00Z",
        expires_at="2026-12-12T10:00:00Z",
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN


def test_unknown_trust_anchor_abstains():
    premises, context, evidence, _ = fixture()
    validation, signer, _, policies, _ = build_validation(evidence)
    checked = verify_validator_attestations(
        evidence, create_validator_attestations(
            evidence, signer=signer, validator_id="missing-validator",
            policy_version="policy-v1", issued_at="2026-12-12T11:00:00Z",
            expires_at="2026-12-12T13:00:00Z",
        ),
        trusted_validator_keys={},
        authorized_validator_keys={},
        expected_policy_versions=policies,
        now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN


def test_policy_version_mismatch_fails():
    premises, context, evidence, _ = fixture()
    _, _, trusted, _, attestations = build_validation(evidence)
    policies = {role: "policy-v2" for role in ValidatorRole}
    checked = verify_validator_attestations(
        evidence, attestations, trusted_validator_keys=trusted,
        authorized_validator_keys=authorization_from_trust(trusted),
        expected_policy_versions=policies, now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_certificate_mismatch_fails():
    premises, context, evidence, _ = fixture()
    validation, *_ = build_validation(
        evidence, certificate_hash_overrides={ValidatorRole.PROVENANCE: "0" * 64}
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.PROVENANCE].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_attestation_replay_across_transition_fails():
    premises, context, evidence, _ = fixture()
    changed_scope = SensitivityCertificateScope(
        evidence.scope.source_state,
        evidence.scope.target_state,
        TransitionRef.from_value({"kind": "different-transition"}),
        evidence.scope.parameter_domain,
        evidence.scope.fe_space,
        evidence.scope.assumptions,
        evidence.scope.theorem,
        evidence.scope.bound,
    )
    changed_evidence = SensitivityEvidence(
        changed_scope, evidence.sensitivity_error_bound,
        evidence.nonlinear_remainder_bound,
    )
    _, _, trusted, policies, attestations = build_validation(evidence)
    checked = verify_validator_attestations(
        changed_evidence, attestations, trusted_validator_keys=trusted,
        authorized_validator_keys=authorization_from_trust(trusted),
        expected_policy_versions=policies, now=TEST_NOW,
    )
    changed_context = TransitionContext(
        context.current_state, context.proposed_source_state,
        context.proposed_target_state, changed_scope.transition,
        context.parameter_domain, context.fe_space, context.assumptions,
    )
    outcomes = evaluate_sbc01(
        premises, changed_context, changed_evidence, checked,
        available_margin=Decimal("0.02"),
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_signed_invalid_validator_result_is_a_violation():
    premises, context, evidence, _ = fixture()
    validation, *_ = build_validation(
        evidence, results={ValidatorRole.BOUND_ARTIFACT: ValidationResult.INVALID}
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, validation, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.BOUND_ARTIFACT].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL



def test_known_key_claiming_another_validator_identity_fails():
    premises, context, evidence, _ = fixture()
    signer = Ed25519Signer.generate()
    attestations = create_validator_attestations(
        evidence, signer=signer, validator_id="claimed-validator",
        policy_version="policy-v1", issued_at="2026-12-12T11:00:00Z",
        expires_at="2026-12-12T13:00:00Z",
    )
    checked = verify_validator_attestations(
        evidence, attestations,
        trusted_validator_keys={"authorized-validator": {
            signer.key_id: signer.public_key_bytes
        }},
        authorized_validator_keys=authorization_from_trust({"authorized-validator": {
            signer.key_id: signer.public_key_bytes
        }}),
        expected_policy_versions={role: "policy-v1" for role in ValidatorRole},
        now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


def test_duplicate_attestation_role_is_unavailable():
    premises, context, evidence, _ = fixture()
    _, _, trusted, policies, attestations = build_validation(evidence)
    checked = verify_validator_attestations(
        evidence, [attestations[0], attestations[0], *attestations[1:]],
        trusted_validator_keys=trusted,
        authorized_validator_keys=authorization_from_trust(trusted),
        expected_policy_versions=policies,
        now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.INDETERMINATE
    assert resolve_sbc01_verdict(outcomes) is Verdict.ABSTAIN



def test_validator_must_be_authorized_for_each_specific_role():
    premises, context, evidence, _ = fixture()
    _, signer, trusted, policies, attestations = build_validation(evidence)
    authorizations = authorization_from_trust(trusted)
    authorizations[ValidatorRole.THEOREM_ARTIFACT] = {}
    checked = verify_validator_attestations(
        evidence, attestations,
        trusted_validator_keys=trusted,
        authorized_validator_keys=authorizations,
        expected_policy_versions=policies,
        now=TEST_NOW,
    )
    outcomes = evaluate_sbc01(
        premises, context, evidence, checked, available_margin=Decimal("0.02")
    )
    assert outcomes[CheckName.ASTT_TRANSITION].status is CheckStatus.OK
    assert outcomes[CheckName.THEOREM_ARTIFACT].status is CheckStatus.VIOLATED
    assert resolve_sbc01_verdict(outcomes) is Verdict.FAIL


class _FakeASTT:
    def __init__(self, report):
        self.report = report

    def validate_transition(self, request):
        assert isinstance(request, ASTTTransitionRequest)
        return self.report


def test_astt_adapter_signs_exact_transition_result():
    _, _, evidence, _ = fixture()
    scope = evidence.scope
    request = ASTTTransitionRequest(
        scope.source_state, scope.target_state, scope.transition
    )
    report = ASTTTransitionValidationReport(
        ValidationResult.VALID, scope.source_state,
        scope.target_state, scope.transition,
    )
    signer = Ed25519Signer.generate()
    attestation = attest_astt_transition(
        _FakeASTT(report), request,
        certificate_hash=evidence.certificate_hash,
        signer=signer,
        validator_id="astt-transition-service",
        policy_version="astt-policy-v1",
        issued_at="2026-12-12T11:00:00Z",
        expires_at="2026-12-12T13:00:00Z",
    )
    assert attestation.role is ValidatorRole.ASTT_TRANSITION
    assert attestation.subject_digest == request.subject_digest
    assert attestation.result is ValidationResult.VALID
    assert attestation.key_id == signer.key_id


def test_astt_adapter_mismatched_report_is_signed_invalid():
    _, _, evidence, _ = fixture()
    scope = evidence.scope
    request = ASTTTransitionRequest(
        scope.source_state, scope.target_state, scope.transition
    )
    wrong_target = StateRef.from_value({"revision": "wrong-target"})
    report = ASTTTransitionValidationReport(
        ValidationResult.VALID, scope.source_state, wrong_target, scope.transition,
    )
    signer = Ed25519Signer.generate()
    attestation = attest_astt_transition(
        _FakeASTT(report), request,
        certificate_hash=evidence.certificate_hash,
        signer=signer,
        validator_id="astt-transition-service",
        policy_version="astt-policy-v1",
        issued_at="2026-12-12T11:00:00Z",
        expires_at="2026-12-12T13:00:00Z",
    )
    assert attestation.result is ValidationResult.INVALID
