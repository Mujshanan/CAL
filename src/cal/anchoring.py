"""Signed CAL evidence checkpoints and portable, offline verification."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .contracts import canonical_json, content_hash
from .ledger import EvidenceLedger, LedgerEvent

_GENESIS_HASH = "0" * 64


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("invalid base64 value") from exc


def _pub_bytes(key: Ed25519PublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _key_id(public_key: bytes) -> str:
    return content_hash({"algorithm": "Ed25519", "public_key": _b64(public_key)})


def _verify_signature(payload: Mapping[str, Any], signature: str, public_key: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            _unb64(signature), canonical_json(dict(payload)).encode("utf-8")
        )
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


@dataclass(frozen=True, slots=True)
class Ed25519Signer:
    """Caller-owned private key. CAL never persists private key bytes."""
    _key: Ed25519PrivateKey

    @classmethod
    def generate(cls) -> Ed25519Signer:
        return cls(Ed25519PrivateKey.generate())

    @classmethod
    def from_private_bytes(cls, raw: bytes) -> Ed25519Signer:
        if len(raw) != 32:
            raise ValueError("Ed25519 private seed must be exactly 32 bytes")
        return cls(Ed25519PrivateKey.from_private_bytes(raw))

    @property
    def public_key_bytes(self) -> bytes:
        return _pub_bytes(self._key.public_key())

    @property
    def key_id(self) -> str:
        return _key_id(self.public_key_bytes)

    def sign(self, message: bytes) -> bytes:
        return self._key.sign(message)


@dataclass(frozen=True, slots=True)
class LedgerCheckpoint:
    schema_version: int
    head_sequence: int
    head_hash: str
    event_count: int
    issued_at: str
    key_id: str
    signature: str
    checkpoint_hash: str

    def unsigned_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version, "head_sequence": self.head_sequence,
            "head_hash": self.head_hash, "event_count": self.event_count,
            "issued_at": self.issued_at, "key_id": self.key_id, "algorithm": "Ed25519",
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.unsigned_payload(), "signature": self.signature,
                "checkpoint_hash": self.checkpoint_hash}

    @classmethod
    def create(cls, ledger: EvidenceLedger, signer: Ed25519Signer,
               *, issued_at: str | None = None) -> LedgerCheckpoint:
        result = ledger.verify()
        if not result.valid:
            raise ValueError("cannot checkpoint invalid ledger: " + "; ".join(result.errors))
        events = ledger.replay()
        sequence = events[-1].sequence if events else 0
        head = events[-1].event_hash if events else _GENESIS_HASH
        unsigned = {
            "schema_version": 1, "head_sequence": sequence, "head_hash": head,
            "event_count": len(events), "issued_at": issued_at or _now(),
            "key_id": signer.key_id, "algorithm": "Ed25519",
        }
        signature = _b64(signer.sign(canonical_json(unsigned).encode("utf-8")))
        digest = content_hash({"checkpoint": unsigned, "signature": signature})
        return cls(1, sequence, head, len(events), unsigned["issued_at"],
                   signer.key_id, signature, digest)


@dataclass(frozen=True, slots=True)
class KeyRotationRecord:
    schema_version: int
    old_key_id: str
    new_key_id: str
    new_public_key: str
    effective_sequence: int
    issued_at: str
    signature: str

    def unsigned_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version, "algorithm": "Ed25519",
            "old_key_id": self.old_key_id, "new_key_id": self.new_key_id,
            "new_public_key": self.new_public_key, "effective_sequence": self.effective_sequence,
            "issued_at": self.issued_at,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.unsigned_payload(), "signature": self.signature}

    @classmethod
    def create(cls, old_signer: Ed25519Signer, new_public_key: bytes, *,
               effective_sequence: int, issued_at: str | None = None) -> KeyRotationRecord:
        if len(new_public_key) != 32 or effective_sequence < 1:
            raise ValueError("invalid new public key or effective sequence")
        unsigned = {
            "schema_version": 1, "algorithm": "Ed25519", "old_key_id": old_signer.key_id,
            "new_key_id": _key_id(new_public_key), "new_public_key": _b64(new_public_key),
            "effective_sequence": effective_sequence, "issued_at": issued_at or _now(),
        }
        signature = _b64(old_signer.sign(canonical_json(unsigned).encode("utf-8")))
        return cls(1, unsigned["old_key_id"], unsigned["new_key_id"],
                   unsigned["new_public_key"], effective_sequence, unsigned["issued_at"], signature)


@dataclass(frozen=True, slots=True)
class AnchorReceipt:
    schema_version: int
    provider_id: str
    checkpoint_hash: str
    head_sequence: int
    head_hash: str
    anchored_at: str
    key_id: str
    signature: str

    def unsigned_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version, "algorithm": "Ed25519",
            "provider_id": self.provider_id, "checkpoint_hash": self.checkpoint_hash,
            "head_sequence": self.head_sequence, "head_hash": self.head_hash,
            "anchored_at": self.anchored_at, "key_id": self.key_id,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.unsigned_payload(), "signature": self.signature}

    @classmethod
    def create(cls, checkpoint: LedgerCheckpoint, provider_id: str, signer: Ed25519Signer,
               *, anchored_at: str | None = None) -> AnchorReceipt:
        if not provider_id.strip():
            raise ValueError("provider_id must not be empty")
        unsigned = {
            "schema_version": 1, "algorithm": "Ed25519", "provider_id": provider_id,
            "checkpoint_hash": checkpoint.checkpoint_hash, "head_sequence": checkpoint.head_sequence,
            "head_hash": checkpoint.head_hash, "anchored_at": anchored_at or _now(),
            "key_id": signer.key_id,
        }
        signature = _b64(signer.sign(canonical_json(unsigned).encode("utf-8")))
        return cls(1, provider_id, checkpoint.checkpoint_hash, checkpoint.head_sequence,
                   checkpoint.head_hash, unsigned["anchored_at"], signer.key_id, signature)


class AnchorProvider(Protocol):
    """Adapter contract for a separately operated external anchoring service."""
    def publish(self, checkpoint: Mapping[str, Any]) -> Mapping[str, Any]:
        """Publish a checkpoint and return a provider-signed receipt."""
        ...


@dataclass(frozen=True, slots=True)
class EvidenceExportVerification:
    valid: bool
    event_count: int
    head_sequence: int
    head_hash: str
    checkpoint_hash: str | None
    errors: tuple[str, ...]


def verify_checkpoint(checkpoint: LedgerCheckpoint | Mapping[str, Any],
                      trusted_public_keys: Mapping[str, bytes]) -> tuple[bool, tuple[str, ...]]:
    data = checkpoint.to_dict() if isinstance(checkpoint, LedgerCheckpoint) else dict(checkpoint)
    errors: list[str] = []
    try:
        unsigned = {key: data[key] for key in (
            "schema_version", "head_sequence", "head_hash", "event_count",
            "issued_at", "key_id", "algorithm")}
        if unsigned["schema_version"] != 1 or unsigned["algorithm"] != "Ed25519":
            errors.append("unsupported checkpoint schema or algorithm")
        public = trusted_public_keys.get(str(unsigned["key_id"]))
        if public is None:
            errors.append("checkpoint signing key is not trusted")
        elif _key_id(public) != unsigned["key_id"] or not _verify_signature(
            unsigned, str(data["signature"]), public
        ):
            errors.append("checkpoint signature or key fingerprint is invalid")
        if content_hash({"checkpoint": unsigned, "signature": data["signature"]}) != data["checkpoint_hash"]:
            errors.append("checkpoint content hash is invalid")
        if unsigned["head_sequence"] != unsigned["event_count"]:
            errors.append("checkpoint event count does not match head sequence")
        if not isinstance(unsigned["head_hash"], str) or len(unsigned["head_hash"]) != 64:
            errors.append("checkpoint head hash is invalid")
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f"malformed checkpoint: {exc}")
    return not errors, tuple(errors)


def verify_anchor_receipt(receipt: AnchorReceipt | Mapping[str, Any],
                          checkpoint: LedgerCheckpoint | Mapping[str, Any],
                          trusted_provider_keys: Mapping[str, bytes]) -> tuple[bool, tuple[str, ...]]:
    data = receipt.to_dict() if isinstance(receipt, AnchorReceipt) else dict(receipt)
    cp = checkpoint.to_dict() if isinstance(checkpoint, LedgerCheckpoint) else dict(checkpoint)
    errors: list[str] = []
    try:
        unsigned = {key: data[key] for key in (
            "schema_version", "algorithm", "provider_id", "checkpoint_hash",
            "head_sequence", "head_hash", "anchored_at", "key_id")}
        public = trusted_provider_keys.get(str(unsigned["key_id"]))
        if unsigned["schema_version"] != 1 or unsigned["algorithm"] != "Ed25519":
            errors.append("unsupported anchor receipt schema or algorithm")
        elif public is None:
            errors.append("anchor provider signing key is not trusted")
        elif _key_id(public) != unsigned["key_id"] or not _verify_signature(
            unsigned, str(data["signature"]), public
        ):
            errors.append("anchor receipt signature or key fingerprint is invalid")
        for field in ("checkpoint_hash", "head_sequence", "head_hash"):
            if unsigned[field] != cp.get(field):
                errors.append(f"anchor receipt {field} does not match checkpoint")
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f"malformed anchor receipt: {exc}")
    return not errors, tuple(errors)


def publish_checkpoint(checkpoint: LedgerCheckpoint, provider: AnchorProvider,
                       trusted_provider_keys: Mapping[str, bytes]) -> AnchorReceipt:
    raw = provider.publish(checkpoint.to_dict())
    valid, errors = verify_anchor_receipt(raw, checkpoint, trusted_provider_keys)
    if not valid:
        raise ValueError("external anchor receipt rejected: " + "; ".join(errors))
    data = dict(raw)
    return AnchorReceipt(data["schema_version"], data["provider_id"], data["checkpoint_hash"],
                         data["head_sequence"], data["head_hash"], data["anchored_at"],
                         data["key_id"], data["signature"])


def append_key_rotation(ledger: EvidenceLedger, old_signer: Ed25519Signer,
                        new_signer: Ed25519Signer, *, issued_at: str | None = None) -> LedgerEvent:
    if not ledger.verify().valid:
        raise ValueError("cannot rotate keys on an invalid ledger")
    sequence = len(ledger.replay()) + 1
    rotation = KeyRotationRecord.create(old_signer, new_signer.public_key_bytes,
                                        effective_sequence=sequence, issued_at=issued_at)
    return ledger.append(event_type="cal.signing_key.rotation", aggregate_id="cal-signing-keys",
                         payload=rotation.to_dict())


class EvidenceExport:
    """Canonical JSON evidence package; offline verification requires no SQLite."""
    @staticmethod
    def create(ledger: EvidenceLedger, checkpoint: LedgerCheckpoint, *,
               anchor_receipt: AnchorReceipt | None = None) -> bytes:
        integrity = ledger.verify()
        if not integrity.valid:
            raise ValueError("cannot export invalid ledger: " + "; ".join(integrity.errors))
        events = ledger.replay()
        sequence = events[-1].sequence if events else 0
        head = events[-1].event_hash if events else _GENESIS_HASH
        if checkpoint.head_sequence != sequence or checkpoint.head_hash != head:
            raise ValueError("checkpoint does not describe current ledger head")
        document = {
            "schema_version": 1,
            "events": [{
                "sequence": event.sequence, "event_type": event.event_type,
                "aggregate_id": event.aggregate_id, "payload": dict(event.payload),
                "previous_hash": event.previous_hash, "event_hash": event.event_hash,
            } for event in events],
            "checkpoint": checkpoint.to_dict(),
            "anchor_receipt": anchor_receipt.to_dict() if anchor_receipt else None,
        }
        return canonical_json(document).encode("utf-8")

    @staticmethod
    def verify(raw: bytes | str, trusted_public_keys: Mapping[str, bytes], *,
               trusted_provider_keys: Mapping[str, bytes] | None = None) -> EvidenceExportVerification:
        errors: list[str] = []
        events: list[dict[str, Any]] = []
        sequence = 0
        previous = _GENESIS_HASH
        checkpoint_hash: str | None = None
        try:
            decoded = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            doc = json.loads(decoded)
            if canonical_json(doc) != decoded:
                errors.append("export is not canonical JSON")
            if doc.get("schema_version") != 1:
                errors.append("unsupported evidence export schema")
            if not isinstance(doc.get("events"), list):
                raise ValueError("events must be a list")
            events = doc["events"]
            for expected, event in enumerate(events, start=1):
                if event.get("sequence") != expected:
                    errors.append(f"event sequence mismatch at {expected}")
                    break
                if event.get("previous_hash") != previous:
                    errors.append(f"previous hash mismatch at sequence {expected}")
                    break
                digest = content_hash({
                    "schema_version": 1, "sequence": event["sequence"],
                    "event_type": event["event_type"], "aggregate_id": event["aggregate_id"],
                    "payload": event["payload"], "previous_hash": event["previous_hash"],
                })
                if digest != event.get("event_hash"):
                    errors.append(f"event hash mismatch at sequence {expected}")
                    break
                previous = event["event_hash"]
            sequence = len(events)
            checkpoint = doc.get("checkpoint")
            if not isinstance(checkpoint, dict):
                errors.append("signed checkpoint is missing")
            else:
                checkpoint_hash = checkpoint.get("checkpoint_hash")
                if checkpoint.get("head_sequence") != sequence or checkpoint.get("head_hash") != previous:
                    errors.append("signed checkpoint does not match exported event chain")
                active_keys = dict(trusted_public_keys)
                current_key_id = next(iter(active_keys)) if len(active_keys) == 1 else None
                for event in events:
                    if event.get("event_type") != "cal.signing_key.rotation":
                        continue
                    try:
                        rotation = dict(event["payload"])
                        unsigned = {key: rotation[key] for key in (
                            "schema_version", "algorithm", "old_key_id", "new_key_id",
                            "new_public_key", "effective_sequence", "issued_at")}
                        old = active_keys.get(unsigned["old_key_id"])
                        new_public = _unb64(unsigned["new_public_key"])
                        if unsigned["schema_version"] != 1 or unsigned["algorithm"] != "Ed25519":
                            raise ValueError("unsupported rotation schema or algorithm")
                        if unsigned["effective_sequence"] != event["sequence"]:
                            raise ValueError("rotation effective sequence does not match ledger position")
                        if old is None or _key_id(old) != unsigned["old_key_id"]:
                            raise ValueError("rotation signer is not trusted")
                        if current_key_id is None or unsigned["old_key_id"] != current_key_id:
                            raise ValueError("rotation does not extend the single trusted signing-key lineage")
                        if _key_id(new_public) != unsigned["new_key_id"]:
                            raise ValueError("new key fingerprint mismatch")
                        if not _verify_signature(unsigned, rotation["signature"], old):
                            raise ValueError("rotation signature is invalid")
                        active_keys[unsigned["new_key_id"]] = new_public
                        current_key_id = unsigned["new_key_id"]
                    except (KeyError, TypeError, ValueError) as exc:
                        errors.append(f"invalid key rotation event: {exc}")
                valid, checkpoint_errors = verify_checkpoint(checkpoint, active_keys)
                errors.extend(checkpoint_errors)
                if current_key_id is not None and checkpoint.get("key_id") != current_key_id:
                    errors.append("checkpoint is not signed by the current rotated key")
            receipt = doc.get("anchor_receipt")
            if receipt is not None:
                if trusted_provider_keys is None:
                    errors.append("anchor receipt supplied without provider trust keys")
                elif isinstance(checkpoint, dict):
                    valid, receipt_errors = verify_anchor_receipt(receipt, checkpoint, trusted_provider_keys)
                    errors.extend(receipt_errors)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, AttributeError) as exc:
            errors.append(f"malformed evidence export: {exc}")
            events = []
            sequence = 0
            previous = _GENESIS_HASH
            checkpoint_hash = None
        return EvidenceExportVerification(not errors, len(events), sequence, previous,
                                          checkpoint_hash, tuple(errors))
