"""CAL-FRK-001: fail-closed freeze-to-release binding recheck.

This module verifies that a release is based on a fresh recomputation of the
complete declared assurance binding, not on a copied freeze-time key.
The current canonicalizer is CAL's Python canonical_json prototype; this module
does not claim RFC 8785/JCS interoperability or external-anchor availability.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .contracts import Verdict, canonical_json, content_hash

SCHEMA_VERSION = 1
CANONICALIZATION_VERSION = "cal-python-json-v1"
DOMAIN = "CAL-FRK-001"
REQUIRED_COMPONENTS = frozenset({
    "canonical_definitions",
    "interface_registry",
    "code_identity",
    "dependency_closure",
    "numerical_environment",
    "input_evidence_digests",
    "verifier_policy",
    "format_versions",
})


def _key_id(public_key: bytes) -> str:
    return content_hash({
        "algorithm": "Ed25519",
        "public_key": base64.b64encode(public_key).decode("ascii"),
    })


def _signature_payload(
    *, project_id: str, revision_id: str, freeze_sequence: int,
    binding_key: str, key_id: str,
) -> dict[str, Any]:
    return {
        "domain": DOMAIN,
        "schema_version": SCHEMA_VERSION,
        "canonicalization_version": CANONICALIZATION_VERSION,
        "project_id": project_id,
        "revision_id": revision_id,
        "freeze_sequence": freeze_sequence,
        "binding_key": binding_key,
        "key_id": key_id,
        "algorithm": "Ed25519",
    }


@dataclass(frozen=True, slots=True)
class BindingSnapshot:
    """Canonicalizable inputs to the freeze/release identity key."""

    components: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.components, Mapping):
            raise TypeError("components must be a mapping")
        keys = set(self.components)
        if keys != REQUIRED_COMPONENTS:
            missing = sorted(REQUIRED_COMPONENTS - keys)
            extra = sorted(keys - REQUIRED_COMPONENTS)
            raise ValueError(f"binding components incomplete; missing={missing}, extra={extra}")
        copied = json.loads(canonical_json(dict(self.components)))
        if any(value is None for value in copied.values()):
            raise ValueError("binding components must not be null")
        object.__setattr__(self, "components", copied)

    @property
    def dependency_closure_complete(self) -> bool:
        closure = self.components["dependency_closure"]
        return isinstance(closure, dict) and closure.get("complete") is True

    @property
    def binding_key(self) -> str:
        return content_hash({
            "domain": DOMAIN,
            "schema_version": SCHEMA_VERSION,
            "canonicalization_version": CANONICALIZATION_VERSION,
            "components": dict(self.components),
        })


@dataclass(frozen=True, slots=True)
class FreezeEnvelope:
    project_id: str
    revision_id: str
    freeze_sequence: int
    binding_key: str
    key_id: str
    signature: str
    schema_version: int = SCHEMA_VERSION
    canonicalization_version: str = CANONICALIZATION_VERSION

    def __post_init__(self) -> None:
        for name in ("project_id", "revision_id", "key_id", "signature"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if self.freeze_sequence < 1:
            raise ValueError("freeze_sequence must be positive")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported freeze envelope schema")
        if self.canonicalization_version != CANONICALIZATION_VERSION:
            raise ValueError("unsupported canonicalization version")
        if len(self.binding_key) != 64 or any(
            ch not in "0123456789abcdef" for ch in self.binding_key
        ):
            raise ValueError("binding_key must be a lowercase SHA-256 digest")

    def unsigned_payload(self) -> dict[str, Any]:
        return _signature_payload(
            project_id=self.project_id,
            revision_id=self.revision_id,
            freeze_sequence=self.freeze_sequence,
            binding_key=self.binding_key,
            key_id=self.key_id,
        )

    @classmethod
    def create(
        cls, *, project_id: str, revision_id: str, freeze_sequence: int,
        snapshot: BindingSnapshot, signer: Any,
    ) -> "FreezeEnvelope":
        if not project_id.strip() or not revision_id.strip():
            raise ValueError("project_id and revision_id must not be empty")
        if not snapshot.dependency_closure_complete:
            raise ValueError("cannot freeze with an incomplete dependency closure")
        key_id = signer.key_id
        payload = _signature_payload(
            project_id=project_id,
            revision_id=revision_id,
            freeze_sequence=freeze_sequence,
            binding_key=snapshot.binding_key,
            key_id=key_id,
        )
        signature = base64.b64encode(
            signer.sign(canonical_json(payload).encode("utf-8"))
        ).decode("ascii")
        return cls(
            project_id=project_id,
            revision_id=revision_id,
            freeze_sequence=freeze_sequence,
            binding_key=snapshot.binding_key,
            key_id=key_id,
            signature=signature,
        )


@dataclass(frozen=True, slots=True)
class ReleaseRecheck:
    verdict: Verdict
    reason_code: str
    freeze_binding_key: str | None
    release_binding_key: str | None


def _verify_freeze_signature(
    envelope: FreezeEnvelope, trusted_public_keys: Mapping[str, bytes]
) -> bool | None:
    """True=valid, False=invalid, None=key unavailable/untrusted."""
    public_key = trusted_public_keys.get(envelope.key_id)
    if public_key is None:
        return None
    if _key_id(public_key) != envelope.key_id:
        return False
    try:
        signature = base64.b64decode(envelope.signature, validate=True)
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            signature, canonical_json(envelope.unsigned_payload()).encode("utf-8")
        )
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def recheck_before_release(
    *,
    envelope: FreezeEnvelope,
    release_snapshot: BindingSnapshot | None,
    trusted_public_keys: Mapping[str, bytes],
    expected_project_id: str,
    expected_revision_id: str,
    authoritative_freeze_sequence: int | None,
    anchor_valid: bool | None,
) -> ReleaseRecheck:
    """Recompute and compare the binding at release; never trust a copied key.

    Missing authoritative sequence/anchor, missing snapshot, or incomplete
    dependency closure yields ABSTAIN. A known invalid signature, stale/forked
    sequence, scope mismatch, or recomputed key mismatch yields FAIL.
    """
    if (release_snapshot is None or authoritative_freeze_sequence is None
            or anchor_valid is None):
        return ReleaseRecheck(Verdict.ABSTAIN, "release_evidence_incomplete",
                              envelope.binding_key, None)
    if not release_snapshot.dependency_closure_complete:
        return ReleaseRecheck(Verdict.ABSTAIN, "dependency_closure_incomplete",
                              envelope.binding_key, release_snapshot.binding_key)
    if anchor_valid is False:
        return ReleaseRecheck(Verdict.FAIL, "freeze_anchor_invalid",
                              envelope.binding_key, None)
    if envelope.project_id != expected_project_id or envelope.revision_id != expected_revision_id:
        return ReleaseRecheck(Verdict.FAIL, "freeze_scope_mismatch",
                              envelope.binding_key, release_snapshot.binding_key)
    if envelope.freeze_sequence != authoritative_freeze_sequence:
        return ReleaseRecheck(Verdict.FAIL, "freeze_sequence_stale_or_forked",
                              envelope.binding_key, release_snapshot.binding_key)
    signature_valid = _verify_freeze_signature(envelope, trusted_public_keys)
    if signature_valid is None:
        return ReleaseRecheck(Verdict.ABSTAIN, "freeze_signing_key_unavailable",
                              envelope.binding_key, release_snapshot.binding_key)
    if not signature_valid:
        return ReleaseRecheck(Verdict.FAIL, "freeze_signature_invalid",
                              envelope.binding_key, release_snapshot.binding_key)
    release_key = release_snapshot.binding_key
    if release_key != envelope.binding_key:
        return ReleaseRecheck(Verdict.FAIL, "freeze_release_key_mismatch",
                              envelope.binding_key, release_key)
    return ReleaseRecheck(Verdict.PASS, "freeze_release_binding_match",
                          envelope.binding_key, release_key)
