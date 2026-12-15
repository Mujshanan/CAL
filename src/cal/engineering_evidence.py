"""Revision-bound engineering evidence contracts.

CAL consumes evidence emitted by external engineering adapters. It does not
load, execute, or trust those adapters. The registered CAL verifier evaluates
this package and resolves a verdict from policy-required independent checks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from .contracts import Verdict, content_hash


def _non_empty(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


def _sha256(value: str, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"{field_name} must be a lowercase SHA-256 digest")


@dataclass(frozen=True, slots=True)
class EngineeringAdapterIdentity:
    """Identity declared by an external producer; not an authorization grant."""

    adapter_id: str
    adapter_version: str
    operation: str
    deterministic: bool

    def __post_init__(self) -> None:
        for name in ("adapter_id", "adapter_version", "operation"):
            _non_empty(getattr(self, name), name)
        if not isinstance(self.deterministic, bool):
            raise TypeError("deterministic must be bool")


@dataclass(frozen=True, slots=True)
class EngineeringRunBinding:
    """Immutable identity of the engineering state and execution revision."""

    project_id: str
    revision_id: str
    run_id: str
    model_fingerprint: str
    input_hash: str
    configuration_hash: str

    def __post_init__(self) -> None:
        for name in ("project_id", "revision_id", "run_id", "model_fingerprint"):
            _non_empty(getattr(self, name), name)
        _sha256(self.input_hash, "input_hash")
        _sha256(self.configuration_hash, "configuration_hash")

    @property
    def binding_hash(self) -> str:
        return content_hash({
            "project_id": self.project_id,
            "revision_id": self.revision_id,
            "run_id": self.run_id,
            "model_fingerprint": self.model_fingerprint,
            "input_hash": self.input_hash,
            "configuration_hash": self.configuration_hash,
        })


@dataclass(frozen=True, slots=True)
class EngineeringArtifactRef:
    """Content-addressed artifact descriptor; paths are deliberately excluded."""

    role: str
    sha256: str
    size_bytes: int
    media_type: str = "application/octet-stream"

    def __post_init__(self) -> None:
        _non_empty(self.role, "role")
        _sha256(self.sha256, "sha256")
        if isinstance(self.size_bytes, bool) or not isinstance(self.size_bytes, int):
            raise TypeError("size_bytes must be an integer")
        if self.size_bytes < 0:
            raise ValueError("size_bytes must be non-negative")
        _non_empty(self.media_type, "media_type")


@dataclass(frozen=True, slots=True)
class EngineeringVerificationCheck:
    """One verifier statement bound to the exact engineering run."""

    check_id: str
    verifier_id: str
    verdict: Verdict
    binding_hash: str
    reason: str
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("check_id", "verifier_id", "reason"):
            _non_empty(getattr(self, name), name)
        if not isinstance(self.verdict, Verdict):
            raise TypeError("verdict must be a CAL Verdict")
        _sha256(self.binding_hash, "binding_hash")
        if not isinstance(self.evidence, Mapping):
            raise TypeError("evidence must be a mapping")
        # Validate the supported JSON subset and detach caller-owned structures.
        copied = content_hash(dict(self.evidence))
        del copied
        import json
        object.__setattr__(
            self, "evidence",
            json.loads(__import__("cal.contracts", fromlist=["canonical_json"]).canonical_json(
                dict(self.evidence)
            )),
        )


@dataclass(frozen=True, slots=True)
class EngineeringEvidencePackage:
    """Evidence envelope accepted from a solver, CAD, mesh, or analysis adapter."""

    domain: str
    adapter: EngineeringAdapterIdentity
    binding: EngineeringRunBinding
    artifacts: tuple[EngineeringArtifactRef, ...]
    checks: tuple[EngineeringVerificationCheck, ...]
    schema_version: int = 1

    def __post_init__(self) -> None:
        _non_empty(self.domain, "domain")
        if self.schema_version != 1:
            raise ValueError("unsupported engineering evidence schema_version")
        if not isinstance(self.adapter, EngineeringAdapterIdentity):
            raise TypeError("adapter must be EngineeringAdapterIdentity")
        if not isinstance(self.binding, EngineeringRunBinding):
            raise TypeError("binding must be EngineeringRunBinding")
        if not isinstance(self.artifacts, tuple) or not self.artifacts:
            raise ValueError("artifacts must be a non-empty tuple")
        if not all(isinstance(item, EngineeringArtifactRef) for item in self.artifacts):
            raise TypeError("artifacts must contain EngineeringArtifactRef values")
        roles = [item.role for item in self.artifacts]
        if len(roles) != len(set(roles)):
            raise ValueError("artifact roles must be unique")
        if not isinstance(self.checks, tuple):
            raise TypeError("checks must be a tuple")
        if not all(isinstance(item, EngineeringVerificationCheck) for item in self.checks):
            raise TypeError("checks must contain EngineeringVerificationCheck values")
        check_ids = [item.check_id for item in self.checks]
        if len(check_ids) != len(set(check_ids)):
            raise ValueError("check_id values must be unique")


def resolve_engineering_verdict(
    package: EngineeringEvidencePackage,
    *,
    mandatory_check_ids: tuple[str, ...],
) -> Verdict:
    """Resolve policy-required checks; never accept an adapter's self-certification.

    Missing, stale, or self-issued mandatory checks produce ABSTAIN. For valid
    independent checks, precedence is ABSTAIN > FAIL > PASS.
    """
    if not isinstance(package, EngineeringEvidencePackage):
        raise TypeError("package must be EngineeringEvidencePackage")
    if not isinstance(mandatory_check_ids, tuple) or not mandatory_check_ids:
        raise ValueError("mandatory_check_ids must be a non-empty tuple")
    if any(not isinstance(item, str) or not item.strip() for item in mandatory_check_ids):
        raise ValueError("mandatory_check_ids must contain non-empty strings")
    if len(mandatory_check_ids) != len(set(mandatory_check_ids)):
        raise ValueError("mandatory_check_ids must be unique")

    by_id = {item.check_id: item for item in package.checks}
    if any(check_id not in by_id for check_id in mandatory_check_ids):
        return Verdict.ABSTAIN

    mandatory = [by_id[check_id] for check_id in mandatory_check_ids]
    for check in mandatory:
        if check.verifier_id == package.adapter.adapter_id:
            return Verdict.ABSTAIN
        if check.binding_hash != package.binding.binding_hash:
            return Verdict.ABSTAIN

    verdicts = [check.verdict for check in mandatory]
    if Verdict.ABSTAIN in verdicts:
        return Verdict.ABSTAIN
    if Verdict.FAIL in verdicts:
        return Verdict.FAIL
    return Verdict.PASS
