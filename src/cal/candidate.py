"""Candidate identity and fail-closed evidence validity decisions.

This module compares declared candidate components. It does not discover dependencies,
prove that a manifest is complete, or validate the truth of an attestation.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any

from .contracts import content_hash


class DependencyStatus(str, Enum):
    COMPLETE = "complete"
    INCOMPLETE = "incomplete"
    UNKNOWN = "unknown"


class EvidenceValidityStatus(str, Enum):
    VALID = "VALID"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class CandidateManifest:
    """Immutable, content-addressed identity for a computational candidate.

    Component values should be stable identifiers or digests, not mutable paths.
    The caller is responsible for computing trustworthy component identities.
    """

    components: Mapping[str, str]
    dependency_status: DependencyStatus = DependencyStatus.COMPLETE
    schema_version: int = 1

    def __post_init__(self) -> None:
        if type(self.schema_version) is not int or self.schema_version != 1:
            raise ValueError("unsupported candidate manifest schema_version")
        try:
            status = DependencyStatus(self.dependency_status)
        except ValueError as exc:
            raise ValueError("dependency_status must be complete, incomplete, or unknown") from exc
        if not isinstance(self.components, Mapping):
            raise TypeError("components must be a mapping")
        normalized: dict[str, str] = {}
        for name, identity in self.components.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("component names must be non-empty strings")
            if not isinstance(identity, str) or not identity.strip():
                raise ValueError(f"identity for component {name!r} must be a non-empty string")
            normalized[name] = identity
        object.__setattr__(self, "components", MappingProxyType(dict(sorted(normalized.items()))))
        object.__setattr__(self, "dependency_status", status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "dependency_status": self.dependency_status.value,
            "components": dict(self.components),
        }

    @property
    def digest(self) -> str:
        """SHA-256 over CAL's deterministic JSON representation."""
        return content_hash(self.to_dict())

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> CandidateManifest:
        if not isinstance(value, Mapping):
            raise TypeError("candidate manifest must be a mapping")
        expected = {"schema_version", "dependency_status", "components"}
        if set(value) != expected:
            raise ValueError("candidate manifest fields do not match schema")
        return cls(
            schema_version=value["schema_version"],
            dependency_status=value["dependency_status"],
            components=value["components"],
        )


@dataclass(frozen=True, slots=True)
class EvidenceValidityDecision:
    """Explainable result of comparing prior evidence identity with a candidate."""

    status: EvidenceValidityStatus
    previous_digest: str
    current_digest: str
    required_components: tuple[str, ...]
    changed_components: tuple[str, ...]
    missing_components: tuple[str, ...]
    reasons: tuple[str, ...]

    @property
    def reusable(self) -> bool:
        """Only VALID evidence may be reused automatically."""
        return self.status is EvidenceValidityStatus.VALID

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "reusable": self.reusable,
            "previous_digest": self.previous_digest,
            "current_digest": self.current_digest,
            "required_components": list(self.required_components),
            "changed_components": list(self.changed_components),
            "missing_components": list(self.missing_components),
            "reasons": list(self.reasons),
        }


class EvidenceValidityEvaluator:
    """Fail-closed comparison of previously accepted and current candidate identity."""

    def evaluate(
        self,
        previous: CandidateManifest,
        current: CandidateManifest,
        *,
        required_components: Iterable[str] | None = None,
    ) -> EvidenceValidityDecision:
        if not isinstance(previous, CandidateManifest) or not isinstance(current, CandidateManifest):
            raise TypeError("previous and current must be CandidateManifest instances")

        if required_components is None:
            required = tuple(sorted(set(previous.components) | set(current.components)))
        else:
            names = list(required_components)
            if any(not isinstance(name, str) or not name.strip() for name in names):
                raise ValueError("required component names must be non-empty strings")
            if len(names) != len(set(names)):
                raise ValueError("required component names must be unique")
            required = tuple(sorted(names))

        missing = tuple(
            name for name in required
            if name not in previous.components or name not in current.components
        )
        changed = tuple(
            name for name in required
            if name in previous.components
            and name in current.components
            and previous.components[name] != current.components[name]
        )

        reasons: list[str] = []
        if changed:
            reasons.append("one or more required candidate components changed")
        if missing:
            reasons.append("one or more required candidate components are missing")
        if previous.dependency_status is not DependencyStatus.COMPLETE:
            reasons.append("previous candidate dependency closure is not confirmed complete")
        if current.dependency_status is not DependencyStatus.COMPLETE:
            reasons.append("current candidate dependency closure is not confirmed complete")
        if not required:
            reasons.append("no required candidate components were supplied")

        if changed:
            status = EvidenceValidityStatus.STALE
        elif missing or not required:
            status = EvidenceValidityStatus.UNKNOWN
        elif (
            previous.dependency_status is not DependencyStatus.COMPLETE
            or current.dependency_status is not DependencyStatus.COMPLETE
        ):
            status = EvidenceValidityStatus.UNKNOWN
        else:
            status = EvidenceValidityStatus.VALID
            reasons.append("all required component identities match and dependency closure is complete")

        return EvidenceValidityDecision(
            status=status,
            previous_digest=previous.digest,
            current_digest=current.digest,
            required_components=required,
            changed_components=changed,
            missing_components=missing,
            reasons=tuple(reasons),
        )
