"""Portable multi-provider witness bundles and checkpoint progression checks (CAL-013)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .anchoring import _GENESIS_HASH, _key_id, verify_anchor_receipt
from .contracts import canonical_json, content_hash


class WitnessRejected(ValueError):
    """A witness bundle or checkpoint transition violates its trust policy."""


@dataclass(frozen=True, slots=True)
class WitnessBundle:
    """Portable provider receipts for one exact signed CAL checkpoint."""

    schema_version: int
    checkpoint: Mapping[str, Any]
    receipts: tuple[Mapping[str, Any], ...]

    @classmethod
    def create(
        cls,
        checkpoint: Mapping[str, Any],
        receipts: Sequence[Mapping[str, Any]],
    ) -> WitnessBundle:
        ordered = tuple(
            dict(item) for item in sorted(receipts, key=lambda item: str(item.get("provider_id", "")))
        )
        return cls(1, dict(checkpoint), ordered)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "checkpoint": dict(self.checkpoint),
            "receipts": [dict(item) for item in self.receipts],
        }

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")

    @classmethod
    def from_bytes(cls, raw: bytes | str) -> WitnessBundle:
        try:
            decoded = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            document = json.loads(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
            raise WitnessRejected(f"malformed witness bundle: {exc}") from exc
        if canonical_json(document) != decoded:
            raise WitnessRejected("witness bundle is not canonical JSON")
        if not isinstance(document, dict) or document.get("schema_version") != 1:
            raise WitnessRejected("unsupported witness bundle schema")
        checkpoint = document.get("checkpoint")
        receipts = document.get("receipts")
        if not isinstance(checkpoint, dict) or not isinstance(receipts, list):
            raise WitnessRejected("witness bundle requires a checkpoint and receipt list")
        if any(not isinstance(item, dict) for item in receipts):
            raise WitnessRejected("every witness receipt must be an object")
        return cls(1, checkpoint, tuple(receipts))


@dataclass(frozen=True, slots=True)
class WitnessVerification:
    valid: bool
    checkpoint_hash: str
    head_sequence: int
    head_hash: str
    provider_ids: tuple[str, ...]
    required_witnesses: int


@dataclass(frozen=True, slots=True)
class CheckpointProgression:
    status: str
    previous_sequence: int
    current_sequence: int
    previous_checkpoint_hash: str
    current_checkpoint_hash: str
    extension_verified: bool


def _validate_checkpoint_shape(checkpoint: Mapping[str, Any]) -> tuple[int, str, str]:
    try:
        sequence = checkpoint["head_sequence"]
        event_count = checkpoint["event_count"]
        head_hash = checkpoint["head_hash"]
        checkpoint_hash = checkpoint["checkpoint_hash"]
        if (
            checkpoint.get("schema_version") != 1
            or isinstance(sequence, bool)
            or not isinstance(sequence, int)
            or sequence < 0
            or isinstance(event_count, bool)
            or not isinstance(event_count, int)
            or event_count != sequence
        ):
            raise ValueError("checkpoint sequence/event count is invalid")
        if (
            not isinstance(head_hash, str)
            or len(head_hash) != 64
            or any(character not in "0123456789abcdef" for character in head_hash)
        ):
            raise ValueError("checkpoint head hash must be a lowercase SHA-256 digest")
        if (
            not isinstance(checkpoint_hash, str)
            or len(checkpoint_hash) != 64
            or any(character not in "0123456789abcdef" for character in checkpoint_hash)
        ):
            raise ValueError("checkpoint hash must be a lowercase SHA-256 digest")
        return sequence, head_hash, checkpoint_hash
    except (KeyError, TypeError) as exc:
        raise WitnessRejected(f"malformed checkpoint: {exc}") from exc
    except ValueError as exc:
        raise WitnessRejected(str(exc)) from exc


def verify_witness_bundle(
    bundle: WitnessBundle | bytes | str,
    *,
    trusted_provider_keys: Mapping[str, Mapping[str, bytes]],
    required_witnesses: int,
    expected_provider_ids: Sequence[str] | None = None,
) -> WitnessVerification:
    """Verify a threshold of distinct provider identities and distinct pinned keys.

    trusted_provider_keys is keyed by provider ID, then by Ed25519 key ID.
    CAL checkpoint signature verification remains a separate obligation: call
    verify_checkpoint or EvidenceExport.verify with the CAL trust roots too.
    """
    if isinstance(bundle, (bytes, str)):
        bundle = WitnessBundle.from_bytes(bundle)
    if bundle.schema_version != 1:
        raise WitnessRejected("unsupported witness bundle schema")
    if isinstance(required_witnesses, bool) or not isinstance(required_witnesses, int):
        raise WitnessRejected("required_witnesses must be a positive integer")
    if required_witnesses < 1:
        raise WitnessRejected("required_witnesses must be a positive integer")
    if not isinstance(trusted_provider_keys, Mapping) or not trusted_provider_keys:
        raise WitnessRejected("provider trust configuration is empty")

    sequence, head_hash, checkpoint_hash = _validate_checkpoint_shape(bundle.checkpoint)

    configured_key_ids: dict[str, str] = {}
    for provider_id, keys in trusted_provider_keys.items():
        if not isinstance(provider_id, str) or not provider_id.strip() or not isinstance(keys, Mapping):
            raise WitnessRejected("provider trust entries must map non-empty IDs to key maps")
        if not keys:
            raise WitnessRejected(f"provider {provider_id!r} has no trusted signing keys")
        for key_id, public_key in keys.items():
            if not isinstance(public_key, bytes) or len(public_key) != 32:
                raise WitnessRejected(f"provider {provider_id!r} has an invalid Ed25519 public key")
            if _key_id(public_key) != key_id:
                raise WitnessRejected(f"provider {provider_id!r} key fingerprint does not match")
            if key_id in configured_key_ids and configured_key_ids[key_id] != provider_id:
                raise WitnessRejected("the same provider signing key is configured for multiple providers")
            configured_key_ids[key_id] = provider_id

    expected = None
    if expected_provider_ids is not None:
        expected = tuple(expected_provider_ids)
        if len(set(expected)) != len(expected):
            raise WitnessRejected("expected provider identities contain duplicates")
        if any(provider_id not in trusted_provider_keys for provider_id in expected):
            raise WitnessRejected("expected provider identity has no configured trust pin")
        if required_witnesses > len(expected):
            raise WitnessRejected("witness threshold exceeds the expected provider set")

    accepted: list[str] = []
    seen: set[str] = set()
    for receipt in bundle.receipts:
        if not isinstance(receipt, Mapping):
            raise WitnessRejected("every witness receipt must be a mapping")
        provider_id = receipt.get("provider_id")
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise WitnessRejected("receipt has no valid provider identity")
        if provider_id in seen:
            raise WitnessRejected(f"duplicate receipt from provider {provider_id!r}")
        seen.add(provider_id)
        if provider_id not in trusted_provider_keys:
            raise WitnessRejected(f"provider {provider_id!r} is not trusted")
        if expected is not None and provider_id not in expected:
            raise WitnessRejected(f"provider {provider_id!r} is outside the expected provider set")
        valid, errors = verify_anchor_receipt(
            receipt, bundle.checkpoint, trusted_provider_keys[provider_id]
        )
        if not valid:
            raise WitnessRejected(
                f"provider {provider_id!r} receipt rejected: " + "; ".join(errors)
            )
        accepted.append(provider_id)

    if len(accepted) < required_witnesses:
        raise WitnessRejected(
            f"witness threshold not met: {len(accepted)} valid, {required_witnesses} required"
        )

    return WitnessVerification(
        valid=True,
        checkpoint_hash=checkpoint_hash,
        head_sequence=sequence,
        head_hash=head_hash,
        provider_ids=tuple(sorted(accepted)),
        required_witnesses=required_witnesses,
    )


def verify_checkpoint_progression(
    previous_checkpoint: Mapping[str, Any],
    current_checkpoint: Mapping[str, Any],
    current_events: Sequence[Mapping[str, Any]],
) -> CheckpointProgression:
    """Verify complete event-chain continuity from the genesis record to current head.

    The complete ordered history is required even for an unchanged checkpoint.
    CAL checkpoint signatures must still be checked against CAL trust roots.
    """
    previous_sequence, previous_head, previous_hash = _validate_checkpoint_shape(
        previous_checkpoint
    )
    current_sequence, current_head, current_hash = _validate_checkpoint_shape(
        current_checkpoint
    )
    if current_sequence < previous_sequence:
        raise WitnessRejected("checkpoint rollback detected: sequence moved backwards")
    if current_sequence == previous_sequence and (
        current_hash != previous_hash or current_head != previous_head
    ):
        raise WitnessRejected("same-sequence checkpoint fork detected")
    if len(current_events) != current_sequence:
        raise WitnessRejected("current event history is incomplete or has extra events")

    previous_event_hash = _GENESIS_HASH
    for expected_sequence, event in enumerate(current_events, start=1):
        try:
            if not isinstance(event, Mapping):
                raise WitnessRejected(f"event at sequence {expected_sequence} is not a mapping")
            actual_sequence = event.get("sequence")
            if (
                isinstance(actual_sequence, bool)
                or actual_sequence != expected_sequence
            ):
                raise WitnessRejected(f"event sequence mismatch at {expected_sequence}")
            if event.get("previous_hash") != previous_event_hash:
                raise WitnessRejected(f"event previous-hash mismatch at {expected_sequence}")
            digest = content_hash({
                "schema_version": 1,
                "sequence": actual_sequence,
                "event_type": event["event_type"],
                "aggregate_id": event["aggregate_id"],
                "payload": event["payload"],
                "previous_hash": event["previous_hash"],
            })
            if digest != event.get("event_hash"):
                raise WitnessRejected(f"event hash mismatch at {expected_sequence}")
            previous_event_hash = digest
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            if isinstance(exc, WitnessRejected):
                raise
            raise WitnessRejected(
                f"malformed event at sequence {expected_sequence}: {exc}"
            ) from exc

    expected_prior_head = (
        _GENESIS_HASH
        if previous_sequence == 0
        else current_events[previous_sequence - 1]["event_hash"]
    )
    if expected_prior_head != previous_head:
        raise WitnessRejected("current event history does not extend the previously witnessed head")
    if previous_event_hash != current_head:
        raise WitnessRejected("current event history does not match the current checkpoint head")

    status = "UNCHANGED" if current_sequence == previous_sequence else "ADVANCED"
    return CheckpointProgression(
        status, previous_sequence, current_sequence, previous_hash, current_hash, True
    )
