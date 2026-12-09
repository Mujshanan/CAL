"""Fail-closed evaluation of whether prior verification evidence can be reused."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .candidate import CandidateManifest


class EvidenceValidity(str, Enum):
    VALID = "VALID"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class EvidenceReference:
    """Identity and dependency scope to which a verification result was bound."""

    candidate_id: str
    dependency_keys: tuple[str, ...]
    dependency_closure_complete: bool

    def __post_init__(self) -> None:
        if not isinstance(self.candidate_id, str) or len(self.candidate_id) != 64:
            raise ValueError("candidate_id must be a SHA-256 identity")
        if not self.dependency_keys:
            raise ValueError("evidence must identify at least one dependency")
        if len(set(self.dependency_keys)) != len(self.dependency_keys):
            raise ValueError("dependency_keys must be unique")
        if any(not key.strip() for key in self.dependency_keys):
            raise ValueError("dependency keys must be non-empty")
        if not isinstance(self.dependency_closure_complete, bool):
            raise TypeError("dependency_closure_complete must be boolean")


@dataclass(frozen=True, slots=True)
class EvidenceValidityResult:
    status: EvidenceValidity
    reasons: tuple[str, ...]
    changed_dependencies: tuple[str, ...] = ()


class EvidenceValidityEvaluator:
    """Compare evidence dependencies across candidates; uncertainty never passes."""

    def evaluate(
        self,
        evidence: EvidenceReference,
        previous: CandidateManifest,
        current: CandidateManifest,
    ) -> EvidenceValidityResult:
        if evidence.candidate_id != previous.candidate_id:
            return EvidenceValidityResult(
                EvidenceValidity.UNKNOWN,
                ("evidence is not bound to the supplied previous candidate",),
            )
        if not (
            evidence.dependency_closure_complete
            and previous.dependency_closure_complete
            and current.dependency_closure_complete
        ):
            return EvidenceValidityResult(
                EvidenceValidity.UNKNOWN,
                ("dependency closure is not established for evidence and both candidates",),
            )

        missing = tuple(
            key for key in evidence.dependency_keys
            if key not in previous.components or key not in current.components
        )
        if missing:
            return EvidenceValidityResult(
                EvidenceValidity.UNKNOWN,
                ("one or more evidence dependencies are missing from a candidate",),
                missing,
            )

        changed = tuple(
            key for key in evidence.dependency_keys
            if previous.components[key] != current.components[key]
        )
        if changed:
            return EvidenceValidityResult(
                EvidenceValidity.STALE,
                ("one or more evidence dependencies changed",),
                changed,
            )

        return EvidenceValidityResult(
            EvidenceValidity.VALID,
            ("all declared evidence dependencies are unchanged",),
        )
