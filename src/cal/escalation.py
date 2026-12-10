"""Domain-neutral escalation event contract.

CAL records escalation state and evidence identity. Domain-specific rules and
thresholds belong to the integrating application, not this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import hashlib
import json
import re
from types import MappingProxyType
from typing import Any, Mapping


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class EscalationSeverity(StrEnum):
    INFO = "INFO"
    SOFT_HOLD = "SOFT_HOLD"
    HARD_STOP = "HARD_STOP"


class EscalationAction(StrEnum):
    CONTINUE = "CONTINUE"
    REQUIRE_ENGINEER_REVIEW = "REQUIRE_ENGINEER_REVIEW"
    HALT_CANDIDATE = "HALT_CANDIDATE"
    HALT_BATCH = "HALT_BATCH"
    PAUSE_AND_REANCHOR = "PAUSE_AND_REANCHOR"
    DISABLE_SURROGATE = "DISABLE_SURROGATE"
    SWITCH_TO_EXACT_ONLY = "SWITCH_TO_EXACT_ONLY"
    EXPORT_PARTIAL_RESULTS = "EXPORT_PARTIAL_RESULTS"


class HumanReviewStatus(StrEnum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    OVERRIDE_AUTHORIZED = "OVERRIDE_AUTHORIZED"


def _json_object(value: Mapping[str, Any], field: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{field} must be a mapping")
    try:
        # Round-trip both validates JSON compatibility and detaches nested data.
        result = json.loads(json.dumps(dict(value), sort_keys=True, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must contain finite JSON-compatible values") from exc
    if not isinstance(result, dict):
        raise ValueError(f"{field} must serialize to a JSON object")
    return result


def _freeze_json(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _require_text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")


def _require_sha256(value: str | None, field: str, *, optional: bool = False) -> None:
    if value is None and optional:
        return
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValueError(f"{field} must be a lowercase 64-character SHA-256 hex digest")


@dataclass(frozen=True, slots=True)
class EscalationEvent:
    """Immutable, canonicalizable record of an automation escalation."""

    run_id: str
    event_id: str
    sequence: int
    rule_id: str
    policy_version: str
    disposition: str
    severity: EscalationSeverity
    workflow_action: EscalationAction
    required_action: str
    input_sha256: str
    policy_manifest_sha256: str
    candidate_id: str | None = None
    candidate_manifest_sha256: str | None = None
    evidence_sha256: str | None = None
    metrics: Mapping[str, Any] | None = None
    human_review_status: HumanReviewStatus = HumanReviewStatus.PENDING
    reviewer_id: str | None = None
    reviewed_at: str | None = None
    schema_version: str = "1.0"
    created_at: str | None = None

    def __post_init__(self) -> None:
        for field in (
            "run_id", "event_id", "rule_id", "policy_version",
            "disposition", "required_action", "schema_version",
        ):
            _require_text(getattr(self, field), field)
        if not isinstance(self.severity, EscalationSeverity):
            raise TypeError("severity must be an EscalationSeverity")
        if not isinstance(self.workflow_action, EscalationAction):
            raise TypeError("workflow_action must be an EscalationAction")
        if not isinstance(self.human_review_status, HumanReviewStatus):
            raise TypeError("human_review_status must be a HumanReviewStatus")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        if self.candidate_id is not None:
            _require_text(self.candidate_id, "candidate_id")
        if self.reviewer_id is not None:
            _require_text(self.reviewer_id, "reviewer_id")
        _require_sha256(self.input_sha256, "input_sha256")
        _require_sha256(self.policy_manifest_sha256, "policy_manifest_sha256")
        _require_sha256(self.candidate_manifest_sha256, "candidate_manifest_sha256", optional=True)
        _require_sha256(self.evidence_sha256, "evidence_sha256", optional=True)
        object.__setattr__(self, "metrics", _freeze_json(_json_object(self.metrics or {}, "metrics")))
        if self.created_at is not None:
            self._validate_timestamp(self.created_at, "created_at")
        if self.reviewed_at is not None:
            self._validate_timestamp(self.reviewed_at, "reviewed_at")
        if self.human_review_status in {
            HumanReviewStatus.ACCEPTED,
            HumanReviewStatus.REJECTED,
            HumanReviewStatus.OVERRIDE_AUTHORIZED,
        } and (self.reviewer_id is None or self.reviewed_at is None):
            raise ValueError("a completed human review requires reviewer_id and reviewed_at")

    @staticmethod
    def _validate_timestamp(value: str, field: str) -> None:
        _require_text(value, field)
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{field} must include a timezone offset")

    def to_dict(self) -> dict[str, Any]:
        """Return a detached JSON-compatible representation."""
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "event_id": self.event_id,
            "sequence": self.sequence,
            "candidate_id": self.candidate_id,
            "rule_id": self.rule_id,
            "policy_version": self.policy_version,
            "disposition": self.disposition,
            "severity": self.severity.value,
            "workflow_action": self.workflow_action.value,
            "metrics": _thaw_json(self.metrics or {}),
            "input_sha256": self.input_sha256,
            "candidate_manifest_sha256": self.candidate_manifest_sha256,
            "policy_manifest_sha256": self.policy_manifest_sha256,
            "evidence_sha256": self.evidence_sha256,
            "required_action": self.required_action,
            "human_review": {
                "status": self.human_review_status.value,
                "reviewer_id": self.reviewer_id,
                "reviewed_at": self.reviewed_at,
            },
            "created_at": self.created_at,
        }

    def canonical_bytes(self) -> bytes:
        """Serialize using CAL's documented sorted-key compact JSON profile."""
        return json.dumps(
            self.to_dict(), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")

    @property
    def event_sha256(self) -> str:
        """Digest of this event payload (not a digital signature or WORM guarantee)."""
        return hashlib.sha256(self.canonical_bytes()).hexdigest()
