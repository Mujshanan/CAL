from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from cal.escalation import (
    EscalationAction,
    EscalationEvent,
    EscalationSeverity,
    HumanReviewStatus,
)


def event(**overrides):
    values = {
        "run_id": "sweep-01",
        "event_id": "ESC-0001",
        "sequence": 1,
        "candidate_id": "FFD-042",
        "rule_id": "ESC-NEAR-LIMIT",
        "policy_version": "ESC-001-v1",
        "disposition": "PASS",
        "severity": EscalationSeverity.SOFT_HOLD,
        "workflow_action": EscalationAction.REQUIRE_ENGINEER_REVIEW,
        "metrics": {"max_e_tilde": 0.94, "ghrs_resets": 1},
        "input_sha256": "a" * 64,
        "candidate_manifest_sha256": "b" * 64,
        "policy_manifest_sha256": "c" * 64,
        "evidence_sha256": "d" * 64,
        "required_action": "Review drift margin before shortlist sign-off",
        "human_review_status": HumanReviewStatus.PENDING,
        "created_at": "2026-12-10T10:00:00Z",
    }
    values.update(overrides)
    return EscalationEvent(**values)


def test_event_has_stable_canonical_digest():
    first = event()
    second = event()
    assert first.canonical_bytes() == second.canonical_bytes()
    assert first.event_sha256 == second.event_sha256
    assert len(first.event_sha256) == 64


def test_nested_metrics_are_detached_from_caller():
    metrics = {"nested": {"value": 1}}
    record = event(metrics=metrics)
    metrics["nested"]["value"] = 2
    assert record.to_dict()["metrics"]["nested"]["value"] == 1
    with pytest.raises(TypeError):
        record.metrics["nested"]["value"] = 3


def test_event_is_frozen():
    record = event()
    with pytest.raises((FrozenInstanceError, AttributeError)):
        record.run_id = "changed"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("input_sha256", "not-a-digest"),
        ("policy_manifest_sha256", "A" * 64),
        ("candidate_manifest_sha256", "xyz"),
        ("evidence_sha256", "xyz"),
    ],
)
def test_rejects_invalid_hashes(field, value):
    with pytest.raises(ValueError):
        event(**{field: value})


def test_rejects_non_finite_metrics():
    with pytest.raises(ValueError):
        event(metrics={"bad": float("nan")})


def test_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        event(created_at="2026-12-10T10:00:00")


def test_completed_review_requires_reviewer_and_timestamp():
    with pytest.raises(ValueError):
        event(human_review_status=HumanReviewStatus.ACCEPTED)


def test_completed_review_records_reviewer_and_timestamp():
    record = event(
        human_review_status=HumanReviewStatus.ACCEPTED,
        reviewer_id="engineer-17",
        reviewed_at="2026-12-10T11:00:00+00:00",
    )
    assert record.to_dict()["human_review"]["status"] == "ACCEPTED"


def test_batch_level_event_can_omit_candidate_and_evidence():
    record = event(
        candidate_id=None,
        candidate_manifest_sha256=None,
        evidence_sha256=None,
        severity=EscalationSeverity.HARD_STOP,
        workflow_action=EscalationAction.HALT_BATCH,
    )
    assert record.to_dict()["candidate_id"] is None
