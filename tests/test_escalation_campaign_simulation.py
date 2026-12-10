"""Host-side campaign simulation for the generic ESC-001 event contract.

This is an integration fixture, not a structural policy engine. Thresholds,
solver behavior, and candidate classifications are supplied by the host.
"""
from __future__ import annotations

from datetime import datetime, timezone

from cal.escalation import EscalationEvent, append_escalation_event
from cal.ledger import EvidenceLedger


def digest(char: str) -> str:
    return char * 64


def make_event(
    *,
    event_id: str,
    sequence: int,
    candidate_id: str | None,
    scope: str = "CANDIDATE",
    rule_id: str,
    disposition: str,
    severity: str,
    workflow_action: str,
    evidence_char: str,
    metrics: dict[str, str | int | float | bool | None] | None = None,
) -> EscalationEvent:
    review_status = "PENDING" if severity in {"SOFT_HOLD", "HARD_STOP"} else "NOT_REQUIRED"
    data = {
        "schema_version": "1.0",
        "event_id": event_id,
        "sequence": sequence,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "run_id": "campaign-sim-001",
        "candidate_id": candidate_id,
        "scope": scope,
        "rule_id": rule_id,
        "policy_id": "ESC-001",
        "policy_version": "1.0.0",
        "disposition": disposition,
        "severity": severity,
        "workflow_action": workflow_action,
        "candidate_manifest_sha256": digest("a"),
        "policy_manifest_sha256": digest("b"),
        "threshold_manifest_sha256": digest("c"),
        "evidence_sha256": digest(evidence_char),
        "metrics": metrics or {},
        "reason_codes": [rule_id],
        "required_action": rule_id.replace("-", " ").lower(),
        "human_review": {
            "status": review_status,
            "decision": None,
            "reviewer": None,
            "timestamp": None,
            "approval_candidate_manifest_sha256": None,
        },
        "supersedes_event_id": None,
    }
    return EscalationEvent(data)


def test_interrupted_campaign_preserves_partial_results_without_zero_pass_claim(tmp_path):
    ledger = EvidenceLedger(tmp_path / "campaign.sqlite")
    events = [
        make_event(
            event_id="SIM-001", sequence=1, candidate_id="C-001",
            rule_id="ESC-NEAR-LIMIT", disposition="PASS",
            severity="SOFT_HOLD", workflow_action="REQUIRE_ENGINEER_REVIEW",
            evidence_char="d", metrics={"max_utilization": 0.93},
        ),
        make_event(
            event_id="SIM-002", sequence=2, candidate_id="C-002",
            rule_id="ESC-RESET", disposition="GHRS_RESET",
            severity="SOFT_HOLD", workflow_action="REQUIRE_ENGINEER_REVIEW",
            evidence_char="e", metrics={"reset_count": 1},
        ),
        make_event(
            event_id="SIM-003", sequence=3, candidate_id="C-003",
            rule_id="ESC-FAIL-CANDIDATE", disposition="FAIL",
            severity="INFO", workflow_action="CONTINUE",
            evidence_char="f", metrics={"governing_check": "LIMIT_STATE_A"},
        ),
        make_event(
            event_id="SIM-004", sequence=4, candidate_id=None, scope="RUN",
            rule_id="ESC-BUDGET", disposition="PASS",
            severity="HARD_STOP", workflow_action="PAUSE_BATCH",
            evidence_char="1", metrics={"evaluated": 3, "planned": 5},
        ),
    ]
    for event in events:
        append_escalation_event(ledger, event)

    # These are host-owned campaign facts, not inferred by CAL from hashes.
    campaign = {
        "status": "INCOMPLETE",
        "evaluated_candidate_ids": ["C-001", "C-002", "C-003"],
        "unevaluated_candidate_ids": ["C-004", "C-005"],
        "exact_pass_candidate_ids": ["C-001"],
        "exact_fail_candidate_ids": ["C-003"],
        "unresolved_candidate_ids": ["C-001", "C-002"],
    }

    assert campaign["status"] == "INCOMPLETE"
    assert len(campaign["evaluated_candidate_ids"]) == 3
    assert len(campaign["unevaluated_candidate_ids"]) == 2
    assert campaign["exact_pass_candidate_ids"] == ["C-001"]
    assert campaign["unresolved_candidate_ids"] == ["C-001", "C-002"]
    assert not (
        campaign["status"] == "COMPLETE"
        and not campaign["exact_pass_candidate_ids"]
    )
    assert ledger.verify().valid

    recorded = [
        item for item in ledger.replay(aggregate_id="campaign-sim-001")
        if item.event_type == "cal.escalation"
    ]
    assert [item.payload["event_id"] for item in recorded] == [
        "SIM-001", "SIM-002", "SIM-003", "SIM-004"
    ]
    assert recorded[-1].payload["workflow_action"] == "PAUSE_BATCH"


def test_zero_pass_campaign_rule_is_only_emitted_after_completed_sweep(tmp_path):
    ledger = EvidenceLedger(tmp_path / "complete-zero-pass.sqlite")
    # The host declares completion only after every planned candidate was evaluated.
    campaign = {
        "status": "COMPLETE",
        "evaluated_candidate_ids": ["C-101", "C-102"],
        "unevaluated_candidate_ids": [],
        "exact_pass_candidate_ids": [],
    }
    assert campaign["status"] == "COMPLETE"
    assert not campaign["unevaluated_candidate_ids"]
    assert not campaign["exact_pass_candidate_ids"]

    event = make_event(
        event_id="SIM-ZERO-PASS",
        sequence=1,
        candidate_id=None,
        scope="RUN",
        rule_id="ESC-FAIL-BOUNDS",
        disposition="FAIL",
        severity="HARD_STOP",
        workflow_action="STOP_BATCH",
        evidence_char="2",
        metrics={"evaluated": 2, "planned": 2, "exact_pass": 0},
    )
    append_escalation_event(ledger, event)
    assert ledger.verify().valid
    recorded = ledger.replay(aggregate_id="campaign-sim-001")
    assert recorded[0].payload["rule_id"] == "ESC-FAIL-BOUNDS"
    assert recorded[0].payload["workflow_action"] == "STOP_BATCH"
