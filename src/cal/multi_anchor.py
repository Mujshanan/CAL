"""Quorum-backed publication and recovery over independent CAL-012 anchor clients.

Provider-retained monotonic checkpoint heads are the durable witness state. The
client does not claim that local state, provider databases, or provider operators
are intrinsically tamper-proof.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .anchor_service import (
    AnchorHTTPClient,
    AnchorRejected,
    AnchorUnavailable,
    RollbackDetected,
    _checkpoint_from_dict,
)
from .anchoring import EvidenceExport
from .ledger import EvidenceLedger
from .contracts import canonical_json
from .witnessing import (
    WitnessBundle,
    WitnessRejected,
    verify_checkpoint_progression,
    verify_witness_bundle,
)


class MultiAnchorHTTPClient:
    """Quorum coordinator over explicitly pinned CAL-012 HTTPS clients.

    Every configured provider has its own provider ID and pinned Ed25519 key.
    A provider outage may be tolerated only while the required quorum remains.
    A provider that responds with invalid or contradictory data is not silently
    treated as an outage.
    """

    def __init__(
        self,
        providers: Mapping[str, AnchorHTTPClient],
        *,
        required_witnesses: int,
    ) -> None:
        if not isinstance(providers, Mapping) or not providers:
            raise ValueError("at least one configured provider is required")
        if (
            isinstance(required_witnesses, bool)
            or not isinstance(required_witnesses, int)
            or required_witnesses < 1
            or required_witnesses > len(providers)
            or required_witnesses <= len(providers) // 2
        ):
            raise ValueError(
                "required_witnesses must be a strict majority of the configured provider set"
            )
        seen_keys: set[str] = set()
        normalized: dict[str, AnchorHTTPClient] = {}
        for provider_id, client in providers.items():
            if not isinstance(provider_id, str) or not provider_id.strip():
                raise ValueError("provider IDs must be non-empty strings")
            if not isinstance(client, AnchorHTTPClient):
                # Duck-typed clients are useful for tests and controlled adapters,
                # but must expose the same identity and key-pin contract.
                required = ("provider_id", "pinned_provider_key_id",
                            "pinned_provider_public_key", "latest", "publish_export")
                if any(not hasattr(client, name) for name in required):
                    raise TypeError("provider clients must implement the pinned anchor client contract")
            if client.provider_id != provider_id:
                raise ValueError("provider mapping key must match the client's provider_id")
            keyring = getattr(
                client,
                "pinned_provider_public_keys",
                {client.pinned_provider_key_id: client.pinned_provider_public_key},
            )
            if not isinstance(keyring, Mapping) or not keyring:
                raise ValueError("each provider must have at least one trusted signing-key pin")
            for key_id, public_key in keyring.items():
                if key_id in seen_keys:
                    raise ValueError("one provider signing key cannot represent multiple providers")
                seen_keys.add(key_id)
            normalized[provider_id] = client
        self.providers = dict(sorted(normalized.items()))
        self.required_witnesses = required_witnesses
        self.trusted_provider_keys = {
            provider_id: dict(getattr(
                client,
                "pinned_provider_public_keys",
                {client.pinned_provider_key_id: client.pinned_provider_public_key},
            ))
            for provider_id, client in self.providers.items()
        }
        self.expected_provider_ids = tuple(self.providers)

    def publish_export(self, raw_export: bytes) -> WitnessBundle:
        """Publish one exact export; return a portable bundle only after quorum."""
        try:
            document = json.loads(raw_export.decode("utf-8"))
            checkpoint = document["checkpoint"]
            if not isinstance(checkpoint, dict):
                raise ValueError("checkpoint must be an object")
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise AnchorRejected(f"malformed evidence export: {exc}") from exc

        receipts: list[Mapping[str, Any]] = []
        unavailable: list[str] = []
        for provider_id, client in self.providers.items():
            try:
                receipt = client.publish_export(raw_export)
            except AnchorUnavailable:
                unavailable.append(provider_id)
                continue
            receipts.append(receipt.to_dict() if hasattr(receipt, "to_dict") else dict(receipt))

        if len(receipts) < self.required_witnesses:
            raise AnchorUnavailable(
                f"provider publication quorum unavailable: {len(receipts)} valid responses, "
                f"{self.required_witnesses} required; unavailable={unavailable}"
            )
        bundle = WitnessBundle.create(checkpoint, receipts)
        try:
            verify_witness_bundle(
                bundle,
                trusted_provider_keys=self.trusted_provider_keys,
                required_witnesses=self.required_witnesses,
                expected_provider_ids=self.expected_provider_ids,
            )
        except WitnessRejected as exc:
            raise AnchorRejected(f"provider publication quorum rejected: {exc}") from exc
        return bundle

    def latest(self) -> dict[str, Any] | None:
        """Return the highest-sequence checkpoint held by a matching provider quorum.

        A lower-sequence provider may be lagging after an interrupted publication.
        A higher minority head prevents fallback to a lower quorum: the coordinator
        never silently selects a stale head when a newer one has been observed.
        """
        observed: list[tuple[str, Mapping[str, Any]]] = []
        unavailable: list[str] = []
        empty: list[str] = []
        for provider_id, client in self.providers.items():
            try:
                value = client.latest()
            except AnchorUnavailable:
                unavailable.append(provider_id)
                continue
            if value is None:
                empty.append(provider_id)
                continue
            if not isinstance(value, Mapping):
                raise AnchorRejected(f"provider {provider_id!r} returned malformed latest state")
            checkpoint = value.get("checkpoint")
            receipt = value.get("receipt")
            if not isinstance(checkpoint, Mapping) or not isinstance(receipt, Mapping):
                raise AnchorRejected(f"provider {provider_id!r} latest state is incomplete")
            if receipt.get("provider_id") != provider_id:
                raise AnchorRejected(f"provider {provider_id!r} returned another provider's receipt")
            observed.append((provider_id, value))

        if not observed:
            if unavailable:
                raise AnchorUnavailable("no provider latest state could be reached")
            return None
        if len(observed) < self.required_witnesses:
            raise AnchorUnavailable(
                f"latest-state quorum unavailable: {len(observed)} providers responded, "
                f"{self.required_witnesses} required; unavailable={unavailable}; empty={empty}"
            )

        by_sequence: dict[int, set[str]] = {}
        for _, value in observed:
            checkpoint = value["checkpoint"]
            sequence = checkpoint.get("head_sequence")
            digest = checkpoint.get("checkpoint_hash")
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
                raise AnchorRejected("provider returned an invalid checkpoint sequence")
            if not isinstance(digest, str) or len(digest) != 64:
                raise AnchorRejected("provider returned an invalid checkpoint hash")
            by_sequence.setdefault(sequence, set()).add(digest)
        if any(len(hashes) > 1 for hashes in by_sequence.values()):
            raise RollbackDetected("providers report conflicting checkpoints at the same sequence")

        maximum_sequence = max(by_sequence)
        latest_group = [
            (provider_id, value) for provider_id, value in observed
            if value["checkpoint"]["head_sequence"] == maximum_sequence
        ]
        if len(latest_group) < self.required_witnesses:
            raise RollbackDetected(
                "newest observed provider head does not have a matching witness quorum; "
                "refusing fallback to a lower-sequence quorum"
            )

        checkpoint = dict(latest_group[0][1]["checkpoint"])
        receipts = [dict(value["receipt"]) for _, value in latest_group]
        bundle = WitnessBundle.create(checkpoint, receipts)
        try:
            verified = verify_witness_bundle(
                bundle,
                trusted_provider_keys=self.trusted_provider_keys,
                required_witnesses=self.required_witnesses,
                expected_provider_ids=self.expected_provider_ids,
            )
        except WitnessRejected as exc:
            raise AnchorRejected(f"latest provider witness quorum rejected: {exc}") from exc

        return {
            "checkpoint": checkpoint,
            "receipts": tuple(receipts),
            "witness_bundle": bundle,
            "provider_ids": verified.provider_ids,
            "required_witnesses": self.required_witnesses,
        }


@dataclass(frozen=True, slots=True)
class MultiProviderEvidenceRecoveryResult:
    destination: str
    event_count: int
    head_hash: str
    checkpoint_hash: str
    provider_ids: tuple[str, ...]
    required_witnesses: int
    witness_bundle: bytes


def verify_multi_provider_recovery_export(
    raw_export: bytes,
    anchor_client: MultiAnchorHTTPClient,
    *,
    trusted_signing_keys: Mapping[str, bytes],
    revoked_signing_key_ids: frozenset[str] = frozenset(),
    previous_checkpoint: Mapping[str, Any] | None = None,
    bootstrap: bool = False,
) -> dict[str, Any]:
    """Verify recovery with trusted-prefix continuity, or explicit first-time bootstrap."""

    try:
        decoded = raw_export.decode("utf-8")
        document = json.loads(decoded)
        checkpoint = _checkpoint_from_dict(document["checkpoint"])
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise AnchorRejected(f"malformed recovery export: {exc}") from exc
    if document.get("anchor_receipt") is not None:
        raise AnchorRejected(
            "multi-provider recovery requires the witness bundle to remain separate "
            "from the legacy single-provider anchor_receipt field"
        )

    verification = EvidenceExport.verify(raw_export, trusted_signing_keys)
    if not verification.valid:
        raise AnchorRejected(
            "recovery export failed offline CAL verification: " + "; ".join(verification.errors)
        )
    if verification.checkpoint_hash is None:
        raise AnchorRejected("recovery export has no signed checkpoint")
    if checkpoint.key_id in revoked_signing_key_ids:
        raise AnchorRejected("recovery export checkpoint signer is revoked or suspended")

    latest = anchor_client.latest()
    if latest is None:
        raise AnchorRejected("no provider witness quorum exists; recovery cannot establish trusted head")
    anchored = latest["checkpoint"]
    if (
        checkpoint.checkpoint_hash != anchored["checkpoint_hash"]
        or checkpoint.head_sequence != anchored["head_sequence"]
        or checkpoint.head_hash != anchored["head_hash"]
    ):
        raise RollbackDetected(
            "recovery export is not the latest checkpoint retained by the provider quorum"
        )

    if not isinstance(bootstrap, bool):
        raise RollbackDetected("bootstrap must be an explicit boolean")
    if bootstrap and previous_checkpoint is not None:
        raise RollbackDetected("bootstrap and previous_checkpoint are mutually exclusive")
    if previous_checkpoint is None and not bootstrap:
        raise RollbackDetected(
            "strict recovery requires a previously trusted checkpoint; "
            "use explicit bootstrap only for first-time enrollment"
        )
    if previous_checkpoint is not None:
        try:
            previous_sequence = previous_checkpoint.get("head_sequence")
            if (
                isinstance(previous_sequence, bool)
                or not isinstance(previous_sequence, int)
                or previous_sequence < 0
                or previous_sequence > len(document["events"])
            ):
                raise WitnessRejected("previous checkpoint sequence is outside the exported history")
            # A currently revoked signer cannot authorize the continuity root.
            if previous_checkpoint.get("key_id") in revoked_signing_key_ids:
                raise WitnessRejected("previous checkpoint signer is revoked or suspended")
            # Verify the prior checkpoint as a real, signed historical prefix, not
            # merely as caller-supplied sequence/head fields. This also replays the
            # CAL signing-key rotation lineage up to that checkpoint.
            prior_document = {
                "schema_version": 1,
                "events": document["events"][:previous_sequence],
                "checkpoint": dict(previous_checkpoint),
                "anchor_receipt": None,
            }
            prior_verification = EvidenceExport.verify(
                canonical_json(prior_document).encode("utf-8"),
                trusted_signing_keys,
            )
            if not prior_verification.valid:
                raise WitnessRejected(
                    "previous checkpoint is not a trusted signed prefix: "
                    + "; ".join(prior_verification.errors)
                )
            progression = verify_checkpoint_progression(
                previous_checkpoint, checkpoint.to_dict(), document["events"]
            )
        except (WitnessRejected, KeyError, TypeError, ValueError) as exc:
            raise RollbackDetected(f"recovery checkpoint progression rejected: {exc}") from exc
    else:
        progression = {
            "status": "BOOTSTRAP",
            "extension_verified": False,
            "previous_checkpoint_hash": None,
            "current_checkpoint_hash": checkpoint.checkpoint_hash,
        }

    bundle: WitnessBundle = latest["witness_bundle"]
    witness_check = verify_witness_bundle(
        bundle,
        trusted_provider_keys=anchor_client.trusted_provider_keys,
        required_witnesses=anchor_client.required_witnesses,
        expected_provider_ids=anchor_client.expected_provider_ids,
    )
    return {
        "verification": verification,
        "checkpoint": checkpoint.to_dict(),
        "witness_bundle": bundle,
        "provider_ids": witness_check.provider_ids,
        "required_witnesses": anchor_client.required_witnesses,
        "progression": progression,
    }


def restore_multi_provider_evidence_export(
    raw_export: bytes,
    destination: str | Path,
    anchor_client: MultiAnchorHTTPClient,
    *,
    trusted_signing_keys: Mapping[str, bytes],
    revoked_signing_key_ids: frozenset[str] = frozenset(),
    previous_checkpoint: Mapping[str, Any] | None = None,
    bootstrap: bool = False,
) -> MultiProviderEvidenceRecoveryResult:
    """Quorum-verify and atomically reconstruct a fresh SQLite evidence ledger."""
    accepted = verify_multi_provider_recovery_export(
        raw_export,
        anchor_client,
        trusted_signing_keys=trusted_signing_keys,
        revoked_signing_key_ids=revoked_signing_key_ids,
        previous_checkpoint=previous_checkpoint,
        bootstrap=bootstrap,
    )
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(f"recovery destination already exists: {target}")
    document = json.loads(raw_export.decode("utf-8"))
    events = document["events"]
    checkpoint = accepted["checkpoint"]
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.restore-", suffix=".sqlite", dir=target.parent
    )
    os.close(fd)
    try:
        with EvidenceLedger(temporary_name) as ledger:
            for expected, source_event in enumerate(events, start=1):
                restored = ledger.append(
                    event_type=source_event["event_type"],
                    aggregate_id=source_event["aggregate_id"],
                    payload=source_event["payload"],
                )
                if (
                    restored.sequence != expected
                    or restored.previous_hash != source_event["previous_hash"]
                    or restored.event_hash != source_event["event_hash"]
                ):
                    raise AnchorRejected(f"restored event hash mismatch at sequence {expected}")
            result = ledger.verify()
            if (
                not result.valid
                or result.event_count != checkpoint["head_sequence"]
                or result.last_hash != checkpoint["head_hash"]
            ):
                raise AnchorRejected(
                    "reconstructed ledger does not match the quorum-witnessed checkpoint"
                )
        os.link(temporary_name, target)
        return MultiProviderEvidenceRecoveryResult(
            destination=str(target),
            event_count=len(events),
            head_hash=checkpoint["head_hash"],
            checkpoint_hash=checkpoint["checkpoint_hash"],
            provider_ids=tuple(accepted["provider_ids"]),
            required_witnesses=accepted["required_witnesses"],
            witness_bundle=accepted["witness_bundle"].to_bytes(),
        )
    finally:
        for suffix in ("", "-journal", "-wal", "-shm"):
            candidate = Path(temporary_name + suffix)
            if candidate.exists():
                candidate.unlink()
