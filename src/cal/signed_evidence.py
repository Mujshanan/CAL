"""Portable Ed25519 signatures for candidate-bound verification evidence."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .anchoring import Ed25519Signer
from .candidate import CandidateManifest
from .contracts import Verdict, canonical_json, content_hash
from .evidence_validity import EvidenceReference


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _key_id(public_key: bytes) -> str:
    return content_hash({"algorithm": "Ed25519", "public_key": base64.b64encode(public_key).decode("ascii")})


def _sha256(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


@dataclass(frozen=True, slots=True)
class SignedCandidateEvidence:
    schema_version: int
    key_id: str
    payload: Mapping[str, Any]
    signature: str

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "algorithm": "Ed25519",
                "key_id": self.key_id, "payload": dict(self.payload), "signature": self.signature}


@dataclass(frozen=True, slots=True)
class SignedEvidenceVerification:
    valid: bool
    key_id: str | None
    candidate_id: str | None
    errors: tuple[str, ...]


def create_signed_candidate_evidence(
    candidate: CandidateManifest, evidence: EvidenceReference, *,
    verifier_id: str, verifier_version: str, policy_id: str, policy_version: str,
    verdict: Verdict, evidence_digest: str, signer: Ed25519Signer,
    issued_at: str | None = None,
) -> SignedCandidateEvidence:
    """Sign candidate inventory, evidence reference, verifier, policy and verdict."""
    if evidence.candidate_id != candidate.candidate_id:
        raise ValueError("evidence reference does not identify the supplied candidate")
    if set(evidence.dependency_keys) != set(candidate.components):
        raise ValueError("evidence reference must cover the complete candidate inventory")
    if evidence.dependency_closure_complete != candidate.dependency_closure_complete:
        raise ValueError("evidence and candidate dependency-closure declarations differ")
    for name, value in (("verifier_id", verifier_id), ("verifier_version", verifier_version),
                        ("policy_id", policy_id), ("policy_version", policy_version)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    if not isinstance(verdict, Verdict):
        raise TypeError("verdict must be a CAL Verdict")
    if not _sha256(evidence_digest):
        raise ValueError("evidence_digest must be a lowercase SHA-256 digest")
    timestamp = issued_at or _now()
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("issued_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("issued_at must include a timezone")
    payload = {
        "candidate": {"candidate_id": candidate.candidate_id, "scope": candidate.scope,
                      "dependency_closure_complete": candidate.dependency_closure_complete,
                      "components": dict(candidate.components)},
        "evidence_reference": {"candidate_id": evidence.candidate_id,
                               "dependency_keys": sorted(evidence.dependency_keys),
                               "dependency_closure_complete": evidence.dependency_closure_complete},
        "verifier": {"id": verifier_id, "version": verifier_version},
        "policy": {"id": policy_id, "version": policy_version},
        "verdict": verdict.value, "evidence_digest": evidence_digest, "issued_at": timestamp,
    }
    signature = base64.b64encode(signer.sign(canonical_json(payload).encode("utf-8"))).decode("ascii")
    return SignedCandidateEvidence(1, signer.key_id, payload, signature)


def verify_signed_candidate_evidence(
    envelope: SignedCandidateEvidence | Mapping[str, Any],
    trusted_public_keys: Mapping[str, bytes],
) -> SignedEvidenceVerification:
    """Verify schema, candidate identity, dependency coverage, trusted key and signature."""
    errors: list[str] = []
    try:
        data = envelope.to_dict() if isinstance(envelope, SignedCandidateEvidence) else dict(envelope)
        if data.get("schema_version") != 1 or data.get("algorithm") != "Ed25519":
            errors.append("unsupported signed evidence schema or algorithm")
        key_id, payload = data.get("key_id"), data.get("payload")
        if not isinstance(key_id, str) or not isinstance(payload, dict):
            raise ValueError("key_id and payload are required")
        candidate, reference = payload.get("candidate"), payload.get("evidence_reference")
        if not isinstance(candidate, dict) or not isinstance(reference, dict):
            raise ValueError("candidate and evidence_reference objects are required")
        components, scope = candidate.get("components"), candidate.get("scope")
        if not isinstance(components, dict) or not isinstance(scope, str):
            raise ValueError("candidate component inventory or scope is malformed")
        reconstructed = CandidateManifest(components, candidate.get("dependency_closure_complete"), scope)
        candidate_id = candidate.get("candidate_id")
        if reconstructed.candidate_id != candidate_id:
            errors.append("candidate manifest identity does not recompute")
        if reference.get("candidate_id") != candidate_id:
            errors.append("evidence reference candidate does not match signed candidate")
        keys = reference.get("dependency_keys")
        if not isinstance(keys, list) or sorted(keys) != sorted(components):
            errors.append("evidence reference does not cover the candidate inventory")
        if reference.get("dependency_closure_complete") is not candidate.get("dependency_closure_complete"):
            errors.append("evidence reference closure declaration differs from candidate")
        if not _sha256(payload.get("evidence_digest")):
            errors.append("evidence digest is malformed")
        if payload.get("verdict") not in {v.value for v in Verdict}:
            errors.append("verification verdict is invalid")
        for section in ("verifier", "policy"):
            item = payload.get(section)
            if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip()
                                                  for k in ("id", "version")):
                errors.append(f"{section} identity is incomplete")
        try:
            issued = datetime.fromisoformat(payload["issued_at"].replace("Z", "+00:00"))
            if issued.tzinfo is None:
                raise ValueError("timezone missing")
        except (KeyError, AttributeError, TypeError, ValueError):
            errors.append("issued_at is not a timezone-aware ISO-8601 timestamp")
        public = trusted_public_keys.get(key_id)
        if public is None:
            errors.append("signing key is not trusted")
        elif not isinstance(public, bytes) or len(public) != 32:
            errors.append("trusted Ed25519 public key must contain 32 bytes")
        elif _key_id(public) != key_id:
            errors.append("signing key fingerprint does not match key_id")
        else:
            try:
                signature = base64.b64decode(data.get("signature", ""), validate=True)
                Ed25519PublicKey.from_public_bytes(public).verify(signature, canonical_json(payload).encode("utf-8"))
            except (InvalidSignature, ValueError, TypeError):
                errors.append("signed evidence signature is invalid")
        return SignedEvidenceVerification(not errors, key_id,
                                          candidate_id if isinstance(candidate_id, str) else None,
                                          tuple(errors))
    except (KeyError, TypeError, ValueError) as exc:
        return SignedEvidenceVerification(False, None, None, (f"malformed signed evidence: {exc}",))
