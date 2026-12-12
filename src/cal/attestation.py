"""Content-addressed artifact attestation for CAL-007.

Attestations bind actual file bytes to a CAL VersionManifest. Paths are host-local
inputs used for verification and are never serialized into evidence records.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from .contracts import content_hash
from .governance import VersionManifest

REQUIRED_ARTIFACT_ROLES = frozenset({"solver", "verifier", "policy", "configuration"})


@dataclass(frozen=True, slots=True)
class ArtifactDigest:
    role: str
    path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class ArtifactVerification:
    valid: bool
    attestation_hash: str
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ArtifactAttestation:
    manifest_hash: str
    artifacts: tuple[ArtifactDigest, ...]
    attestation_hash: str

    @staticmethod
    def _digest(role: str, path: str | Path) -> ArtifactDigest:
        source = Path(path)
        if source.is_symlink():
            raise ValueError(f"{role} artifact must not be a symbolic link")
        if not source.is_file():
            raise ValueError(f"{role} artifact must be an existing regular file")
        raw = source.read_bytes()
        return ArtifactDigest(
            role=role,
            path=str(source.resolve()),
            sha256=hashlib.sha256(raw).hexdigest(),
            size_bytes=len(raw),
        )

    @staticmethod
    def _payload(manifest_hash: str, artifacts: tuple[ArtifactDigest, ...]) -> dict:
        return {
            "manifest_hash": manifest_hash,
            "artifacts": [
                {"role": item.role, "sha256": item.sha256, "size_bytes": item.size_bytes}
                for item in artifacts
            ],
        }

    @classmethod
    def create(
        cls, manifest: VersionManifest, artifact_files: Mapping[str, str | Path]
    ) -> ArtifactAttestation:
        roles = set(artifact_files)
        missing = REQUIRED_ARTIFACT_ROLES - roles
        extra = roles - REQUIRED_ARTIFACT_ROLES
        if missing or extra:
            raise ValueError(
                f"artifact roles mismatch; missing={sorted(missing)}, extra={sorted(extra)}"
            )
        artifacts = tuple(
            cls._digest(role, artifact_files[role])
            for role in sorted(REQUIRED_ARTIFACT_ROLES)
        )
        payload = cls._payload(manifest.manifest_hash, artifacts)
        return cls(
            manifest_hash=manifest.manifest_hash,
            artifacts=artifacts,
            attestation_hash=content_hash(payload),
        )

    @property
    def artifact_hashes(self) -> dict[str, str]:
        return {item.role: item.sha256 for item in self.artifacts}

    def verify(self, manifest: VersionManifest) -> ArtifactVerification:
        errors: list[str] = []
        if self.manifest_hash != manifest.manifest_hash:
            errors.append("artifact attestation is bound to a different version manifest")
        roles = [item.role for item in self.artifacts]
        if set(roles) != REQUIRED_ARTIFACT_ROLES or len(roles) != len(set(roles)):
            errors.append("artifact role set is incomplete or contains duplicates")
        for item in self.artifacts:
            try:
                actual = self._digest(item.role, item.path)
            except (OSError, ValueError) as exc:
                errors.append(f"{item.role} artifact cannot be verified: {exc}")
                continue
            if actual.sha256 != item.sha256:
                errors.append(f"{item.role} artifact content hash mismatch")
            if actual.size_bytes != item.size_bytes:
                errors.append(f"{item.role} artifact size mismatch")
        expected_hash = content_hash(self._payload(self.manifest_hash, self.artifacts))
        if expected_hash != self.attestation_hash:
            errors.append("artifact attestation hash is invalid")
        return ArtifactVerification(
            valid=not errors,
            attestation_hash=self.attestation_hash,
            errors=tuple(errors),
        )
