"""Domain-agnostic escalation-event validation and CAL ledger integration.

CAL validates workflow-control records. Domain policies remain responsible for
engineering thresholds, equations, and professional decisions.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping
from json import loads as json_loads

from .contracts import canonical_json
from .ledger import EvidenceLedger, LedgerEvent

_SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
_RULE_ID = re.compile(r"^[A-Z][A-Z0-9_-]+$")
_DISPOSITIONS = {"PASS", "FAIL", "ABSTAIN", "GHRS_RESET"}
_SEVERITIES = {"INFO", "SOFT_HOLD", "HARD_STOP"}
_SCOPES = {"CANDIDATE", "RUN", "BATCH"}
_ACTIONS = {
    "CONTINUE", "REQUIRE_ENGINEER_REVIEW", "STOP_CANDIDATE",
    "PAUSE_BATCH", "DISABLE_SURROGATE", "EXACT_ONLY", "STOP_BATCH",
}
_HARD_STOP_ACTIONS = {
    "STOP_CANDIDATE", "PAUSE_BATCH", "DISABLE_SURROGATE",
    "EXACT_ONLY", "STOP_BATCH",
}


@dataclass(frozen=True, slots=True)
class EscalationValidation:
    valid: bool
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True, init=False)
class EscalationEvent:
    """Validated event whose canonical payload cannot be mutated after construction."""

    _canonical_payload: str

    def __init__(self, data: Mapping[str, Any]) -> None:
        copied = json_loads(canonical_json(dict(data)))
        result = validate_escalation_event(copied)
        if not result.valid:
            raise ValueError("invalid escalation event: " + "; ".join(result.errors))
        object.__setattr__(self, "_canonical_payload", canonical_json(copied))

    @property
    def data(self) -> Mapping[str, Any]:
        """Return a fresh decoded copy; callers cannot mutate the validated event."""
        return json_loads(self._canonical_payload)

    def to_dict(self) -> dict[str, Any]:
        return json_loads(self._canonical_payload)

    @property
    def event_id(self) -> str:
        return str(self.data["event_id"])

    @property
    def run_id(self) -> str:
        return str(self.data["run_id"])

    @property
    def sequence(self) -> int:
        return int(self.data["sequence"])

    @property
    def severity(self) -> str:
        return str(self.data["severity"])

    @property
    def workflow_action(self) -> str:
        return str(self.data["workflow_action"])


@dataclass(frozen=True, slots=True)
class EscalationTransition:
    allowed: bool
    action: str
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HumanApproval:
    """A separate engineer decision bound to one recorded escalation event."""

    escalation_event_id: str
    candidate_manifest_sha256: str
    evidence_sha256: str
    policy_manifest_sha256: str
    decision: str
    reviewer: str
    timestamp: str


def _is_timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _is_digest(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256.fullmatch(value))


def validate_escalation_event(data: Mapping[str, Any]) -> EscalationValidation:
    """Validate the core event contract without importing domain-specific policy."""
    errors: list[str] = []
    if not isinstance(data, Mapping):
        return EscalationValidation(False, ("event must be a mapping",))

    allowed = {
        "schema_version", "event_id", "sequence", "occurred_at", "run_id",
        "candidate_id", "scope", "rule_id", "policy_id", "policy_version",
        "disposition", "severity", "workflow_action", "candidate_manifest_sha256",
        "policy_manifest_sha256", "threshold_manifest_sha256", "evidence_sha256",
        "metrics", "reason_codes", "required_action", "human_review", "supersedes_event_id",
    }
    unknown = set(data) - allowed
    if unknown:
        return EscalationValidation(
            False,
            tuple(
                f"unknown field: {key}" for key in sorted(unknown, key=str)
            ),
        )

    required = (
        "schema_version", "event_id", "sequence", "occurred_at", "run_id",
        "scope", "rule_id", "policy_id", "policy_version", "disposition",
        "severity", "workflow_action", "candidate_manifest_sha256",
        "policy_manifest_sha256", "evidence_sha256", "metrics",
        "required_action", "human_review",
    )
    for key in required:
        if key not in data:
            errors.append(f"missing required field: {key}")

    if errors:
        return EscalationValidation(False, tuple(errors))

    if data["schema_version"] != "1.0":
        errors.append("unsupported schema_version")
    for key in ("event_id", "run_id", "rule_id", "policy_id", "policy_version", "required_action"):
        if not isinstance(data[key], str) or not data[key].strip():
            errors.append(f"{key} must be a non-empty string")
    if isinstance(data["rule_id"], str) and not _RULE_ID.fullmatch(data["rule_id"]):
        errors.append("rule_id must use uppercase letters, digits, underscores, or hyphens")
    if type(data["sequence"]) is not int or data["sequence"] < 1:
        errors.append("sequence must be a positive integer")
    if not _is_timestamp(data["occurred_at"]):
        errors.append("occurred_at must be a timezone-aware ISO-8601 timestamp")
    if not isinstance(data["scope"], str) or data["scope"] not in _SCOPES:
        errors.append("scope is invalid")
    candidate_id = data.get("candidate_id")
    if candidate_id is not None and (
        not isinstance(candidate_id, str) or not candidate_id.strip()
    ):
        errors.append("candidate_id must be null or a non-empty string")
    if data["scope"] == "CANDIDATE" and (
        not isinstance(candidate_id, str) or not candidate_id.strip()
    ):
        errors.append("candidate scope requires a non-empty candidate_id")
    supersedes_event_id = data.get("supersedes_event_id")
    if supersedes_event_id is not None and (
        not isinstance(supersedes_event_id, str) or not supersedes_event_id.strip()
    ):
        errors.append("supersedes_event_id must be null or a non-empty string")
    if not isinstance(data["disposition"], str) or data["disposition"] not in _DISPOSITIONS:
        errors.append("disposition is invalid")
    if not isinstance(data["severity"], str) or data["severity"] not in _SEVERITIES:
        errors.append("severity is invalid")
    if not isinstance(data["workflow_action"], str) or data["workflow_action"] not in _ACTIONS:
        errors.append("workflow_action is invalid")

    for key in ("candidate_manifest_sha256", "policy_manifest_sha256", "evidence_sha256"):
        if not _is_digest(data[key]):
            errors.append(f"{key} must be a 64-character hexadecimal SHA-256 digest")
    threshold = data.get("threshold_manifest_sha256")
    if threshold is not None and not _is_digest(threshold):
        errors.append("threshold_manifest_sha256 must be null or a SHA-256 digest")

    metrics = data["metrics"]
    if not isinstance(metrics, Mapping):
        errors.append("metrics must be an object")
    else:
        for key, value in metrics.items():
            if not isinstance(key, str) or not key:
                errors.append("metric names must be non-empty strings")
            if value is not None and type(value) not in (str, int, float, bool):
                errors.append(f"metric {key!r} must be a scalar JSON value")
            elif isinstance(value, float) and not math.isfinite(value):
                errors.append(f"metric {key!r} must be finite")

    reason_codes = data.get("reason_codes", [])
    if (not isinstance(reason_codes, list)
            or any(not isinstance(item, str) or not item for item in reason_codes)
            or len(set(reason_codes)) != len(reason_codes)):
        errors.append("reason_codes must be a list of unique non-empty strings")

    review = data["human_review"]
    if not isinstance(review, Mapping):
        errors.append("human_review must be an object")
    else:
        allowed_review = {
            "status", "decision", "reviewer", "timestamp",
            "approval_candidate_manifest_sha256",
        }
        unknown_review = set(review) - allowed_review
        if unknown_review:
            errors.extend(
                f"unknown human_review field: {key}"
                for key in sorted(unknown_review, key=str)
            )
        for key in ("status", "decision", "reviewer", "timestamp"):
            if key not in review:
                errors.append(f"missing human_review field: {key}")
        status = review.get("status")
        if not isinstance(status, str) or status not in {"NOT_REQUIRED", "PENDING", "COMPLETED"}:
            errors.append("human_review.status is invalid")
        decision = review.get("decision")
        if decision is not None and (
            not isinstance(decision, str)
            or decision not in {"ACCEPT", "REJECT", "REQUEST_CORRECTION", "AUTHORIZE_RERUN"}
        ):
            errors.append("human_review.decision is invalid")
        if review.get("reviewer") is not None and (
            not isinstance(review["reviewer"], str) or not review["reviewer"].strip()
        ):
            errors.append("human_review.reviewer must be null or non-empty")
        if review.get("timestamp") is not None and not _is_timestamp(review["timestamp"]):
            errors.append("human_review.timestamp must be null or timezone-aware ISO-8601")
        approval_hash = review.get("approval_candidate_manifest_sha256")
        if approval_hash is not None and not _is_digest(approval_hash):
            errors.append("approval candidate digest is malformed")

    if data["disposition"] == "ABSTAIN" and (
        data["severity"] != "HARD_STOP"
        or not isinstance(data["workflow_action"], str)
        or data["workflow_action"] not in _HARD_STOP_ACTIONS
    ):
        errors.append("ABSTAIN requires HARD_STOP and a stop action")
    if data["disposition"] == "GHRS_RESET" and (
        data["severity"] == "INFO" or data["workflow_action"] == "CONTINUE"
    ):
        errors.append("GHRS_RESET requires a hold or stop action")
    if data["severity"] == "HARD_STOP" and (
        not isinstance(data["workflow_action"], str)
        or data["workflow_action"] not in _HARD_STOP_ACTIONS
    ):
        errors.append("HARD_STOP cannot permit continuation or soft review only")
    if data["severity"] == "SOFT_HOLD":
        if data["workflow_action"] != "REQUIRE_ENGINEER_REVIEW":
            errors.append("SOFT_HOLD requires REQUIRE_ENGINEER_REVIEW")
        if not isinstance(review, Mapping) or review.get("status") != "PENDING":
            errors.append("SOFT_HOLD requires human_review.status=PENDING")
    if data["severity"] == "INFO" and data["workflow_action"] != "CONTINUE":
        errors.append("INFO requires CONTINUE")

    return EscalationValidation(not errors, tuple(errors))


def validate_escalation_transition(
    event: EscalationEvent, requested_action: str
) -> EscalationTransition:
    """Prevent an existing event from being weakened or silently cleared.

    Recovery is represented by a new, authorized event; this function never
    mutates or clears the original escalation.
    """
    errors: list[str] = []
    if not isinstance(requested_action, str) or requested_action not in _ACTIONS:
        errors.append("requested workflow action is invalid")
    elif requested_action != event.workflow_action:
        errors.append(
            "an escalation event is immutable; recovery requires a new authorized event"
        )
    return EscalationTransition(not errors, requested_action, tuple(errors))


def validate_human_approval(
    approval: HumanApproval,
    *,
    candidate_manifest_sha256: str,
    evidence_sha256: str,
    policy_manifest_sha256: str,
) -> tuple[bool, tuple[str, ...]]:
    """Ensure approval applies to the exact candidate, evidence, and policy reviewed."""
    errors: list[str] = []
    if (
        not isinstance(approval.escalation_event_id, str)
        or not approval.escalation_event_id.strip()
    ):
        errors.append("escalation_event_id must be a non-empty string")
    if not isinstance(approval.decision, str) or approval.decision not in {
        "ACCEPT", "REJECT", "REQUEST_CORRECTION", "AUTHORIZE_RERUN"
    }:
        errors.append("approval decision is invalid")
    if not isinstance(approval.reviewer, str) or not approval.reviewer.strip():
        errors.append("reviewer must not be empty")
    if not _is_timestamp(approval.timestamp):
        errors.append("approval timestamp must be timezone-aware ISO-8601")
    expected = {
        "candidate_manifest_sha256": candidate_manifest_sha256,
        "evidence_sha256": evidence_sha256,
        "policy_manifest_sha256": policy_manifest_sha256,
    }
    for field, current in expected.items():
        recorded = getattr(approval, field)
        if not _is_digest(recorded) or recorded != current:
            errors.append(f"approval {field} does not match current reviewed state")
    return not errors, tuple(errors)



def validate_escalation_recovery(
    previous_event: EscalationEvent,
    recovery_event: EscalationEvent,
    approval: HumanApproval,
) -> tuple[bool, tuple[str, ...]]:
    """Validate an explicitly approved, event-linked recovery as a new event.

    This never changes the previous event or turns its disposition into PASS.
    The host must still perform the authorized rerun and independently verify
    the new evidence before treating the new event as acceptable.
    """
    errors: list[str] = []
    previous = previous_event.to_dict()
    recovery = recovery_event.to_dict()

    if recovery_event.run_id != previous_event.run_id:
        errors.append("recovery event must belong to the same run")
    if recovery_event.sequence <= previous_event.sequence:
        errors.append("recovery event sequence must follow the previous event")
    if recovery.get("supersedes_event_id") != previous_event.event_id:
        errors.append("recovery event must reference the event it supersedes")
    if previous.get("scope") != recovery.get("scope"):
        errors.append("recovery event scope must match the previous event")
    if previous.get("scope") == "CANDIDATE" and (
        previous.get("candidate_id") != recovery.get("candidate_id")
    ):
        errors.append("candidate recovery must retain the same candidate identity")

    valid, approval_errors = validate_human_approval(
        approval,
        candidate_manifest_sha256=previous["candidate_manifest_sha256"],
        evidence_sha256=previous["evidence_sha256"],
        policy_manifest_sha256=previous["policy_manifest_sha256"],
    )
    if not valid:
        errors.extend(approval_errors)
    if approval.escalation_event_id != previous_event.event_id:
        errors.append("recovery approval must reference the previous escalation event")

    allowed_decisions = (
        {"AUTHORIZE_RERUN"}
        if previous_event.severity == "HARD_STOP"
        else {"ACCEPT", "AUTHORIZE_RERUN"}
        if previous_event.severity == "SOFT_HOLD"
        else set()
    )
    if (
        not isinstance(approval.decision, str)
        or approval.decision not in allowed_decisions
    ):
        errors.append("approval decision does not authorize this recovery")

    return not errors, tuple(errors)

def append_escalation_event(
    ledger: EvidenceLedger, event: EscalationEvent
) -> LedgerEvent:
    """Append an escalation event to the CAL ledger.

    Sequence is per run. This helper assumes a single writer per run; deployments
    with concurrent writers should serialize event creation at the workflow host.
    """
    existing = ledger.replay(aggregate_id=event.run_id)
    prior = [item for item in existing if item.event_type == "cal.escalation"]
    expected = len(prior) + 1
    if event.sequence != expected:
        raise ValueError(f"run escalation sequence must be {expected}, got {event.sequence}")
    all_events = ledger.replay()
    if any(
        item.event_type == "cal.escalation"
        and item.payload.get("event_id") == event.event_id
        for item in all_events
    ):
        raise ValueError("duplicate escalation event_id in CAL ledger")

    supersedes_id = event.data.get("supersedes_event_id")
    if supersedes_id is not None:
        previous_record = next(
            (
                item for item in prior
                if item.payload.get("event_id") == supersedes_id
            ),
            None,
        )
        if previous_record is None:
            raise ValueError("recovery event must supersede a recorded event in this run")
        previous_event = EscalationEvent(previous_record.payload)
        if any(
            item.sequence > previous_record.sequence
            and item.event_type == "cal.escalation"
            and (
                item.payload.get("candidate_id") == previous_record.payload.get("candidate_id")
                if previous_record.payload.get("scope") == "CANDIDATE"
                else item.payload.get("scope") == previous_record.payload.get("scope")
            )
            for item in prior
        ):
            raise ValueError("recovery event cannot supersede an already superseded event")
        approval_record = next(
            (
                item for item in existing
                if item.event_type == "cal.human_approval"
                and item.payload.get("escalation_event_id") == supersedes_id
            ),
            None,
        )
        if approval_record is None:
            raise ValueError("recovery requires a recorded human approval")
        approval = HumanApproval(**approval_record.payload)
        valid, errors = validate_escalation_recovery(
            previous_event, event, approval
        )
        if not valid:
            raise ValueError("recovery rejected: " + "; ".join(errors))

    return ledger.append(
        event_type="cal.escalation",
        aggregate_id=event.run_id,
        payload=event.to_dict(),
    )



def append_human_approval(
    ledger: EvidenceLedger,
    *,
    run_id: str,
    approval: HumanApproval,
    candidate_manifest_sha256: str,
    evidence_sha256: str,
    policy_manifest_sha256: str,
) -> LedgerEvent:
    """Append a separate engineer decision after checking its exact evidence binding."""
    valid, errors = validate_human_approval(
        approval,
        candidate_manifest_sha256=candidate_manifest_sha256,
        evidence_sha256=evidence_sha256,
        policy_manifest_sha256=policy_manifest_sha256,
    )
    if not valid:
        raise ValueError("human approval rejected: " + "; ".join(errors))
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    recorded_events = ledger.replay(aggregate_id=run_id)
    target = next(
        (
            item for item in recorded_events
            if item.event_type == "cal.escalation"
            and item.payload.get("event_id") == approval.escalation_event_id
        ),
        None,
    )
    if target is None:
        raise ValueError("approval references an escalation event not recorded in this run")
    target_scope = target.payload.get("scope")
    target_candidate = target.payload.get("candidate_id")
    for later in recorded_events:
        if later.event_type != "cal.escalation" or later.sequence <= target.sequence:
            continue
        same_scope = later.payload.get("scope") == target_scope
        same_candidate = (
            target_scope == "CANDIDATE"
            and later.payload.get("candidate_id") == target_candidate
        )
        if same_candidate or (target_scope in {"RUN", "BATCH"} and same_scope):
            raise ValueError("approval references a superseded escalation event")
    for field, expected in (
        ("candidate_manifest_sha256", candidate_manifest_sha256),
        ("evidence_sha256", evidence_sha256),
        ("policy_manifest_sha256", policy_manifest_sha256),
    ):
        if target.payload.get(field) != expected:
            raise ValueError(f"approval {field} does not match the recorded escalation event")

    payload = {
        "escalation_event_id": approval.escalation_event_id,
        "candidate_manifest_sha256": approval.candidate_manifest_sha256,
        "evidence_sha256": approval.evidence_sha256,
        "policy_manifest_sha256": approval.policy_manifest_sha256,
        "decision": approval.decision,
        "reviewer": approval.reviewer,
        "timestamp": approval.timestamp,
    }
    return ledger.append(
        event_type="cal.human_approval",
        aggregate_id=run_id,
        payload=payload,
    )
