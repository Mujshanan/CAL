import math
import pytest

from cal.agent_execution import (
    AgentExecutionController, AgentOperation, AgentRole, ArtifactStatus,
    CandidateProposal, DeterministicEngineeringError, DeterministicEvidence,
    ExecutionDecision, MalformedProposalError, PinnedExecutionConfig, RunMode, RunnerTimeoutError,
    TransientIOError, Verdict, combine_verdicts, create_stamped_record,
    quarantine_invalid_record, role_allows, validate_pre_stamp,
)


def config(**overrides):
    values = dict(
        run_id="run-001", template_id="ksa_villa_standard",
        template_version="1.0.0", preset_id="ksa_villa_standard_v1",
        run_mode=RunMode.CERTIFIED_PILOT, limit_tau=1.0,
        max_splits=4, max_probes=4, max_local=4, max_agent_retries=1,
    )
    values.update(overrides)
    return PinnedExecutionConfig(**values)


def candidate():
    return CandidateProposal("column-C1", {"width": 0.3}, {"width": 0.01}, 0.95)


def evidence(**overrides):
    values = dict(
        code_ok=True, center_dcr=0.7, slack=0.1, resolved=True,
        reason_codes=(), evidence={"solver": "reference", "dcr": 0.7},
    )
    values.update(overrides)
    return DeterministicEvidence(**values)


def test_role_allowlist_denies_privileged_mutations():
    assert role_allows(AgentRole.ORCHESTRATOR, AgentOperation.INVOKE_RUNNER)
    assert role_allows(AgentRole.PROPOSER, AgentOperation.EMIT_CANDIDATE)
    assert not role_allows(AgentRole.PROPOSER, AgentOperation.WRITE_MANIFEST)
    assert not role_allows(AgentRole.ORCHESTRATOR, AgentOperation.CHANGE_SCOPE)
    assert not role_allows(AgentRole.TRIAGE_PACKAGER, AgentOperation.CHANGE_VERDICT)


def test_retry_limit_cannot_be_configured_above_one():
    with pytest.raises(ValueError, match="MAX_AGENT_RETRIES"):
        config(max_agent_retries=2)


def test_invalid_config_rejects_nonfinite_tau():
    with pytest.raises(ValueError, match="LIMIT_TAU"):
        config(limit_tau=math.inf)


def test_split_budget_exhaustion_abstains_immediately():
    controller = AgentExecutionController(config(max_splits=1))
    def runner(c, consume_split):
        assert consume_split()
        assert not consume_split()
        return evidence()
    result = controller.execute_one(lambda: candidate(), runner)
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_codes == ("BUDGET_EXHAUSTED",)


def test_one_probe_allows_one_runner_after_malformed_proposer_retry():
    controller = AgentExecutionController(config(max_probes=1))
    calls = 0
    def proposer():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise MalformedProposalError("first tuple malformed")
        return candidate()
    result = controller.execute_one(proposer, lambda c, consume_split: evidence())
    assert result.verdict is Verdict.PASS
    assert result.retries_used == 1
    assert calls == 2
    assert result.budget["probes_used"] == 1


def test_malformed_proposal_retries_at_most_once():
    controller = AgentExecutionController(config())
    calls = 0
    def proposer():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise MalformedProposalError("first response malformed")
        return candidate()
    result = controller.execute_one(proposer, lambda c, consume_split: evidence())
    assert result.verdict is Verdict.PASS
    assert calls == 2
    assert result.retries_used == 1


@pytest.mark.parametrize("exc", [TransientIOError("io"), RunnerTimeoutError("timeout")])
def test_transient_proposer_failures_retry_once(exc):
    controller = AgentExecutionController(config())
    calls = 0
    def proposer():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise exc
        return candidate()
    result = controller.execute_one(proposer, lambda c, consume_split: evidence())
    assert result.verdict is Verdict.PASS
    assert calls == 2
    assert result.retries_used == 1


def test_deterministic_engineering_error_is_fail_and_not_retried():
    controller = AgentExecutionController(config())
    calls = 0
    def proposer():
        nonlocal calls
        calls += 1
        raise DeterministicEngineeringError("invalid geometry")
    result = controller.execute_one(proposer, lambda c, consume_split: evidence())
    assert result.verdict is Verdict.FAIL
    assert calls == 1
    assert result.retries_used == 0


def test_runner_timeout_retries_once_within_remaining_budget():
    controller = AgentExecutionController(config())
    calls = 0
    def runner(c, b):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RunnerTimeoutError("timeout")
        return evidence()
    result = controller.execute_one(lambda: candidate(), runner)
    assert result.verdict is Verdict.PASS
    assert calls == 2
    assert result.retries_used == 1


def test_runner_timeout_does_not_retry_after_retry_cap():
    controller = AgentExecutionController(config(max_agent_retries=0))
    calls = 0
    def runner(c, b):
        nonlocal calls
        calls += 1
        raise RunnerTimeoutError("timeout")
    result = controller.execute_one(lambda: candidate(), runner)
    assert result.verdict is Verdict.ABSTAIN
    assert calls == 1
    assert result.retries_used == 0


def test_invalid_runner_evidence_abstains():
    controller = AgentExecutionController(config())
    result = controller.execute_one(lambda: candidate(), lambda c, consume_split: {"verdict": "PASS"})
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_codes[0].startswith("RUNNER_OUTPUT_TYPE_INVALID")


def test_nonfinite_runner_evidence_abstains():
    controller = AgentExecutionController(config())
    result = controller.execute_one(
        lambda: candidate(), lambda c, consume_split: evidence(slack=float("nan"))
    )
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_codes[0].startswith("INVALID_RUNNER_EVIDENCE")


def test_unresolved_runner_evidence_abstains_even_when_center_passes():
    controller = AgentExecutionController(config())
    result = controller.execute_one(
        lambda: candidate(), lambda c, consume_split: evidence(resolved=False, reason_codes=("OUT_OF_SCOPE",))
    )
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_codes == ("OUT_OF_SCOPE",)


def test_enclosure_exceedance_fails():
    controller = AgentExecutionController(config(limit_tau=0.75))
    result = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    assert result.verdict is Verdict.FAIL
    assert result.worst_case_dcr == pytest.approx(0.8)


def test_deterministic_code_failure_fails():
    controller = AgentExecutionController(config())
    result = controller.execute_one(
        lambda: candidate(), lambda c, consume_split: evidence(code_ok=False)
    )
    assert result.verdict is Verdict.FAIL


def test_verdict_precedence_is_abstain_then_fail_then_pass():
    assert combine_verdicts([Verdict.PASS, Verdict.FAIL]) is Verdict.FAIL
    assert combine_verdicts([Verdict.FAIL, Verdict.ABSTAIN]) is Verdict.ABSTAIN
    assert combine_verdicts([Verdict.PASS, Verdict.PASS]) is Verdict.PASS
    assert combine_verdicts([]) is Verdict.ABSTAIN


def test_shadow_never_certifies_even_on_pass():
    controller = AgentExecutionController(config(run_mode=RunMode.SHADOW))
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    record = create_stamped_record(controller.config, decision, template_approved=True)
    assert record.artifact_status is ArtifactStatus.SHADOW_ONLY


@pytest.mark.parametrize("verdict", [Verdict.FAIL, Verdict.ABSTAIN])
def test_pilot_nonpass_is_draft_and_not_retrain_eligible(verdict):
    controller = AgentExecutionController(config())
    if verdict is Verdict.FAIL:
        decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence(code_ok=False))
    else:
        decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence(resolved=False))
    record = create_stamped_record(controller.config, decision, template_approved=True, human_audited=True)
    assert record.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert not record.eligible_for_retrain


def test_pilot_pass_requires_approved_template_to_certify():
    controller = AgentExecutionController(config())
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    record = create_stamped_record(controller.config, decision, template_approved=False, human_audited=True)
    assert record.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert record.eligible_for_retrain


def test_certified_requires_pass_approved_template_and_valid_evidence():
    controller = AgentExecutionController(config())
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    record = create_stamped_record(controller.config, decision, template_approved=True)
    assert record.artifact_status is ArtifactStatus.CERTIFIED
    assert record.verdict is Verdict.PASS
    assert record.professional_approval.value == "PENDING"


def test_prestamp_detects_manifest_payload_tampering():
    controller = AgentExecutionController(config())
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    record = create_stamped_record(controller.config, decision, template_approved=True)
    # Reconstructing a payload with a changed version cannot validate against this record.
    with pytest.raises(ValueError, match="MANIFEST_HASH_MISMATCH"):
        validate_pre_stamp(record, manifest_payload={
            "schema": "cal.agent_execution_record.v1",
            "run_id": "run-001", "template_id": "ksa_villa_standard",
            "template_version": "tampered", "preset_id": "ksa_villa_standard_v1",
            "run_mode": "certified_pilot", "verdict": "PASS",
            "artifact_status": "CERTIFIED", "eligible_for_retrain": False,
            "reason_codes": [], "evidence_sha256": record.evidence_sha256,
            "budget": {}, "worst_case_dcr": 0.8, "candidate_id": "column-C1",
        })


def test_abstain_never_enters_retraining_even_if_human_audited():
    controller = AgentExecutionController(config())
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence(resolved=False))
    record = create_stamped_record(controller.config, decision, template_approved=True, human_audited=True)
    assert not record.eligible_for_retrain
    assert record.verdict is Verdict.ABSTAIN


def test_empty_reason_codes_is_valid_but_field_is_present():
    controller = AgentExecutionController(config())
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    record = create_stamped_record(controller.config, decision, template_approved=True)
    assert record.reason_codes == ()


def test_invalid_pre_stamp_record_is_quarantined_without_trusting_source_hash():
    quarantined = quarantine_invalid_record(
        {
            "run_id": "run-001",
            "template_id": "ksa_villa_standard",
            "template_version": "1.0.0",
            "preset_id": "ksa_villa_standard_v1",
            "manifest_sha256": "not-a-digest",
            "verdict": "PASS",
            "artifact_status": "CERTIFIED",
            "eligible_for_retrain": True,
        },
        reason_code="PRESTAMP_MANIFEST_SHA256_INVALID",
    )
    assert quarantined.verdict is Verdict.ABSTAIN
    assert quarantined.artifact_status is ArtifactStatus.DRAFT_UNVERIFIED
    assert not quarantined.eligible_for_retrain
    assert quarantined.source_manifest_sha256 is None
    assert len(quarantined.quarantine_sha256) == 64


def test_quarantine_does_not_invent_missing_identity_fields():
    quarantined = quarantine_invalid_record({}, reason_code="REQUIRED_FIELD_MISSING")
    assert quarantined.run_id is None
    assert quarantined.template_id is None
    assert quarantined.verdict is Verdict.ABSTAIN
    assert not quarantined.eligible_for_retrain


def test_verdict_aggregation_rejects_untrusted_values():
    with pytest.raises(TypeError, match="INVALID_VALUE"):
        combine_verdicts([Verdict.PASS, "ABSTAIN"])


def test_pre_stamp_rejects_forged_pass_outside_pinned_enclosure():
    controller = AgentExecutionController(config())
    forged = ExecutionDecision(
        run_id="run-001", candidate_id="column-C1", verdict=Verdict.PASS,
        worst_case_dcr=1.2, reason_codes=(),
        evidence_sha256="a" * 64,
        budget={
            "splits_used": 0, "max_splits": 4,
            "probes_used": 1, "max_probes": 4,
            "local_used": 1, "max_local": 4,
            "budget_violation": 0,
        },
        retries_used=0,
    )
    with pytest.raises(ValueError, match="PINNED_LIMIT"):
        create_stamped_record(controller.config, forged, template_approved=True)


def test_pre_stamp_rejects_budget_config_mismatch():
    controller = AgentExecutionController(config())
    decision = controller.execute_one(lambda: candidate(), lambda c, consume_split: evidence())
    forged = ExecutionDecision(
        run_id=decision.run_id, candidate_id=decision.candidate_id,
        verdict=decision.verdict, worst_case_dcr=decision.worst_case_dcr,
        reason_codes=decision.reason_codes, evidence_sha256=decision.evidence_sha256,
        budget={**decision.budget, "max_probes": 99},
        retries_used=decision.retries_used,
    )
    with pytest.raises(ValueError, match="BUDGET_CONFIG_MISMATCH"):
        create_stamped_record(controller.config, forged, template_approved=True)


def test_agent_execution_uses_cal_canonical_verdict_and_hashing() -> None:
    from cal.contracts import Verdict as CanonicalVerdict, content_hash
    from cal.agent_execution import sha256_json
    assert Verdict is CanonicalVerdict
    assert sha256_json({"x": 1, "y": [2, 3]}) == content_hash({"x": 1, "y": [2, 3]})
