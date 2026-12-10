from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from cal.escalation import (
    EscalationEvent,
    HumanApproval,
    append_escalation_event,
    append_human_approval,
    validate_escalation_event,
    validate_escalation_transition,
    validate_human_approval,
)
from cal.ledger import EvidenceLedger


def digest(char: str) -> str:
    return char * 64


def event_data(**updates):
    data = {
        "schema_version": "1.0",
        "event_id": "ESC-0001",
        "sequence": 1,
        "occurred_at": "2026-12-10T12:00:00Z",
        "run_id": "run-001",
        "candidate_id": "candidate-001",
        "scope": "CANDIDATE",
        "rule_id": "ESC-NEAR-LIMIT",
        "policy_id": "ESC-001",
        "policy_version": "1.0.0",
        "disposition": "PASS",
        "severity": "SOFT_HOLD",
        "workflow_action": "REQUIRE_ENGINEER_REVIEW",
        "candidate_manifest_sha256": digest("a"),
        "policy_manifest_sha256": digest("b"),
        "threshold_manifest_sha256": digest("c"),
        "evidence_sha256": digest("d"),
        "metrics": {"max_utilization": 0.94, "resets": 1},
        "reason_codes": ["NEAR_LIMIT_EXACT_CONFIRMED"],
        "required_action": "Engineer review required",
        "human_review": {
            "status": "PENDING",
            "decision": None,
            "reviewer": None,
            "timestamp": None,
            "approval_candidate_manifest_sha256": None,
        },
        "supersedes_event_id": None,
    }
    data.update(updates)
    return data


def test_valid_pass_can_be_soft_held():
    result = validate_escalation_event(event_data())
    assert result.valid
    event = EscalationEvent(event_data())
    assert event.data["disposition"] == "PASS"


def test_hard_stop_cannot_allow_continue():
    data = event_data(
        severity="HARD_STOP",
        workflow_action="CONTINUE",
        human_review={**event_data()["human_review"], "status": "PENDING"},
    )
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("HARD_STOP" in error for error in result.errors)


def test_soft_hold_requires_engineer_review_and_pending_status():
    data = event_data(
        workflow_action="CONTINUE",
        human_review={**event_data()["human_review"], "status": "NOT_REQUIRED"},
    )
    result = validate_escalation_event(data)
    assert not result.valid


def test_candidate_scope_requires_candidate_id():
    data = event_data()
    data.pop("candidate_id")
    assert not validate_escalation_event(data).valid


def test_rejects_malformed_hash_and_timestamp():
    data = event_data(candidate_manifest_sha256="bad", occurred_at="yesterday")
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("candidate_manifest_sha256" in error for error in result.errors)
    assert any("occurred_at" in error for error in result.errors)


def test_rejects_unknown_disposition_and_nested_metric():
    data = event_data(disposition="MAYBE", metrics={"bad": {"nested": True}})
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("disposition" in error for error in result.errors)
    assert any("scalar" in error for error in result.errors)


def test_soft_hold_cannot_transition_to_continue():
    event = EscalationEvent(event_data())
    result = validate_escalation_transition(event, "CONTINUE")
    assert not result.allowed


def test_hard_stop_cannot_transition_to_continue():
    data = event_data(
        severity="HARD_STOP",
        workflow_action="PAUSE_BATCH",
        scope="BATCH",
        candidate_id=None,
        disposition="ABSTAIN",
    )
    event = EscalationEvent(data)
    assert not validate_escalation_transition(event, "CONTINUE").allowed


def test_info_event_can_continue():
    data = event_data(
        severity="INFO",
        workflow_action="CONTINUE",
        human_review={**event_data()["human_review"], "status": "NOT_REQUIRED"},
    )
    event = EscalationEvent(data)
    assert validate_escalation_transition(event, "CONTINUE").allowed


def test_human_approval_is_bound_to_candidate_evidence_and_policy():
    approval = HumanApproval(
        escalation_event_id="ESC-0001",
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    assert validate_human_approval(
        approval,
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
    )[0]
    valid, errors = validate_human_approval(
        approval,
        candidate_manifest_sha256=digest("e"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
    )
    assert not valid
    assert any("candidate_manifest_sha256" in error for error in errors)


def test_append_escalation_event_and_verify_ledger(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    event = EscalationEvent(event_data())
    recorded = append_escalation_event(ledger, event)
    assert recorded.event_type == "cal.escalation"
    assert recorded.sequence == 1
    assert ledger.verify().valid


def test_run_sequence_must_be_contiguous(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    event = EscalationEvent(event_data(sequence=2))
    with pytest.raises(ValueError, match="sequence"):
        append_escalation_event(ledger, event)


def test_duplicate_event_id_is_rejected(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    first = EscalationEvent(event_data())
    append_escalation_event(ledger, first)
    duplicate = EscalationEvent(event_data(sequence=2))
    with pytest.raises(ValueError, match="duplicate"):
        append_escalation_event(ledger, duplicate)



def test_event_payload_cannot_be_mutated_after_validation():
    event = EscalationEvent(event_data())
    exposed_copy = event.data
    exposed_copy["severity"] = "INFO"
    assert event.data["severity"] == "SOFT_HOLD"


def test_unhashable_enum_values_are_rejected_without_raising():
    data = event_data(disposition=["PASS"], severity=["HARD_STOP"], workflow_action=[])
    result = validate_escalation_event(data)
    assert not result.valid


def test_non_finite_metric_is_rejected():
    data = event_data(metrics={"bad": float("nan")})
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("finite" in error for error in result.errors)



def test_human_approval_is_recorded_as_separate_ledger_event(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    append_escalation_event(ledger, EscalationEvent(event_data()))
    approval = HumanApproval(
        escalation_event_id="ESC-0001",
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    recorded = append_human_approval(
        ledger,
        run_id="run-001",
        approval=approval,
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
    )
    assert recorded.event_type == "cal.human_approval"
    assert recorded.payload["candidate_manifest_sha256"] == digest("a")
    assert ledger.verify().valid


def test_mismatched_approval_is_not_recorded(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    approval = HumanApproval(
        escalation_event_id="ESC-0001",
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    with pytest.raises(ValueError, match="candidate_manifest_sha256"):
        append_human_approval(
            ledger,
            run_id="run-001",
            approval=approval,
            candidate_manifest_sha256=digest("e"),
            evidence_sha256=digest("d"),
            policy_manifest_sha256=digest("b"),
        )
    assert ledger.replay() == ()


def test_transition_rejects_unhashable_action():
    event = EscalationEvent(event_data())
    result = validate_escalation_transition(event, [])
    assert not result.allowed



def test_published_json_schema_is_valid_json_and_declares_core_fields():
    schema_path = Path(__file__).parents[1] / "schemas" / "escalation-event.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert "disposition" in schema["properties"]
    assert "severity" in schema["properties"]
    assert "workflow_action" in schema["properties"]



def test_approval_cannot_reference_unrecorded_escalation(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    approval = HumanApproval(
        escalation_event_id="ESC-NOT-RECORDED",
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    with pytest.raises(ValueError, match="not recorded"):
        append_human_approval(
            ledger,
            run_id="run-001",
            approval=approval,
            candidate_manifest_sha256=digest("a"),
            evidence_sha256=digest("d"),
            policy_manifest_sha256=digest("b"),
        )
    assert ledger.replay() == ()


def test_approval_cannot_be_reused_after_escalation_evidence_changes(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    append_escalation_event(ledger, EscalationEvent(event_data()))
    approval = HumanApproval(
        escalation_event_id="ESC-0001",
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("e"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    with pytest.raises(ValueError, match="recorded escalation event"):
        append_human_approval(
            ledger,
            run_id="run-001",
            approval=approval,
            candidate_manifest_sha256=digest("a"),
            evidence_sha256=digest("e"),
            policy_manifest_sha256=digest("b"),
        )



def test_event_id_is_unique_across_runs(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    append_escalation_event(ledger, EscalationEvent(event_data()))
    second_run_duplicate = EscalationEvent(
        event_data(run_id="run-002", candidate_id="candidate-002")
    )
    with pytest.raises(ValueError, match="duplicate escalation event_id"):
        append_escalation_event(ledger, second_run_duplicate)


def test_approval_is_rejected_after_same_candidate_is_re_escalated(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    append_escalation_event(ledger, EscalationEvent(event_data()))
    append_escalation_event(
        ledger,
        EscalationEvent(
            event_data(
                event_id="ESC-0002",
                sequence=2,
                evidence_sha256=digest("e"),
                disposition="ABSTAIN",
                severity="HARD_STOP",
                workflow_action="STOP_CANDIDATE",
                human_review={
                    "status": "PENDING",
                    "decision": None,
                    "reviewer": None,
                    "timestamp": None,
                    "approval_candidate_manifest_sha256": None,
                },
            )
        ),
    )
    approval = HumanApproval(
        escalation_event_id="ESC-0001",
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    with pytest.raises(ValueError, match="superseded"):
        append_human_approval(
            ledger,
            run_id="run-001",
            approval=approval,
            candidate_manifest_sha256=digest("a"),
            evidence_sha256=digest("d"),
            policy_manifest_sha256=digest("b"),
        )



def test_abstain_requires_hard_stop():
    data = event_data(
        disposition="ABSTAIN",
        severity="INFO",
        workflow_action="CONTINUE",
        human_review={
            "status": "NOT_REQUIRED",
            "decision": None,
            "reviewer": None,
            "timestamp": None,
            "approval_candidate_manifest_sha256": None,
        },
    )
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("ABSTAIN requires HARD_STOP" in error for error in result.errors)


def test_ghrs_reset_cannot_silently_continue():
    data = event_data(
        disposition="GHRS_RESET",
        severity="INFO",
        workflow_action="CONTINUE",
        human_review={
            "status": "NOT_REQUIRED",
            "decision": None,
            "reviewer": None,
            "timestamp": None,
            "approval_candidate_manifest_sha256": None,
        },
    )
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("GHRS_RESET requires" in error for error in result.errors)


def test_optional_candidate_id_must_be_null_or_non_empty_string():
    data = event_data(scope="RUN", candidate_id=[])
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("candidate_id must be null" in error for error in result.errors)



def test_rule_id_must_match_contract_identifier_format():
    data = event_data(rule_id="near-limit")
    result = validate_escalation_event(data)
    assert not result.valid
    assert any("rule_id must use uppercase" in error for error in result.errors)



def test_hard_stop_recovery_requires_recorded_authorization_and_new_event(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    original_data = event_data(
        disposition="ABSTAIN",
        severity="HARD_STOP",
        workflow_action="STOP_CANDIDATE",
    )
    original = EscalationEvent(original_data)
    append_escalation_event(ledger, original)

    approval = HumanApproval(
        escalation_event_id=original.event_id,
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="AUTHORIZE_RERUN",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    append_human_approval(
        ledger,
        run_id=original.run_id,
        approval=approval,
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
    )

    recovery = EscalationEvent(
        event_data(
            event_id="ESC-0002",
            sequence=2,
            disposition="PASS",
            severity="INFO",
            workflow_action="CONTINUE",
            supersedes_event_id=original.event_id,
            human_review={
                "status": "NOT_REQUIRED",
                "decision": None,
                "reviewer": None,
                "timestamp": None,
                "approval_candidate_manifest_sha256": None,
            },
        )
    )
    append_escalation_event(ledger, recovery)
    escalation_ids = [
        item.payload["event_id"]
        for item in ledger.replay(aggregate_id=original.run_id)
        if item.event_type == "cal.escalation"
    ]
    assert escalation_ids == ["ESC-0001", "ESC-0002"]
    assert original.data["disposition"] == "ABSTAIN"
    assert ledger.verify().valid


def test_recovery_without_recorded_engineer_approval_is_rejected(tmp_path):
    ledger = EvidenceLedger(tmp_path / "events.sqlite")
    original = EscalationEvent(
        event_data(
            disposition="ABSTAIN",
            severity="HARD_STOP",
            workflow_action="STOP_CANDIDATE",
        )
    )
    append_escalation_event(ledger, original)
    recovery = EscalationEvent(
        event_data(
            event_id="ESC-0002",
            sequence=2,
            disposition="PASS",
            severity="INFO",
            workflow_action="CONTINUE",
            supersedes_event_id=original.event_id,
            human_review={
                "status": "NOT_REQUIRED",
                "decision": None,
                "reviewer": None,
                "timestamp": None,
                "approval_candidate_manifest_sha256": None,
            },
        )
    )
    with pytest.raises(ValueError, match="recorded human approval"):
        append_escalation_event(ledger, recovery)
    assert len([
        item for item in ledger.replay(aggregate_id=original.run_id)
        if item.event_type == "cal.escalation"
    ]) == 1


def test_hard_stop_recovery_rejects_accept_without_rerun_authority():
    original = EscalationEvent(
        event_data(
            disposition="ABSTAIN",
            severity="HARD_STOP",
            workflow_action="STOP_CANDIDATE",
        )
    )
    recovery = EscalationEvent(
        event_data(
            event_id="ESC-0002",
            sequence=2,
            disposition="PASS",
            severity="INFO",
            workflow_action="CONTINUE",
            supersedes_event_id=original.event_id,
            human_review={
                "status": "NOT_REQUIRED",
                "decision": None,
                "reviewer": None,
                "timestamp": None,
                "approval_candidate_manifest_sha256": None,
            },
        )
    )
    approval = HumanApproval(
        escalation_event_id=original.event_id,
        candidate_manifest_sha256=digest("a"),
        evidence_sha256=digest("d"),
        policy_manifest_sha256=digest("b"),
        decision="ACCEPT",
        reviewer="licensed-engineer-id",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    from cal.escalation import validate_escalation_recovery

    valid, errors = validate_escalation_recovery(original, recovery, approval)
    assert not valid
    assert any("does not authorize" in error for error in errors)
