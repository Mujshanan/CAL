"""Durable, fail-closed witness-policy acceptance and activation (CAL-016).

SQLite transactions provide local crash consistency and an auditable hash chain.
They are not WORM storage and do not create a distributed atomic commit.
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .anchoring import Ed25519Signer, _key_id
from .contracts import canonical_json, content_hash
from .witness_policy import (
    PolicyRejected,
    PolicyTransition,
    WitnessPolicy,
    verify_policy_transition,
)

_GENESIS_HASH = "0" * 64
_SCHEMA_VERSION = 1


class PolicyStoreRejected(PolicyRejected):
    """A durable policy-store operation or recovery history is rejected."""


@dataclass(frozen=True, slots=True)
class ActivationAcknowledgement:
    activation_id: str
    epoch: int
    policy_digest: str
    provider_id: str
    key_id: str
    signature: str

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "purpose": "cal.witness_policy.activation_ack",
            "activation_id": self.activation_id,
            "epoch": self.epoch,
            "policy_digest": self.policy_digest,
            "provider_id": self.provider_id,
            "key_id": self.key_id,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.payload(), "signature": self.signature}


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise PolicyStoreRejected("invalid activation signature encoding") from exc


def create_activation_ack(
    activation_id: str,
    policy: WitnessPolicy,
    provider_id: str,
    signer: Ed25519Signer,
) -> ActivationAcknowledgement:
    """Create a provider-signed acknowledgement for one exact activation attempt."""
    if not activation_id.strip() or provider_id not in policy.providers:
        raise PolicyStoreRejected("activation ID and policy member provider are required")
    if signer.key_id != policy.providers[provider_id]:
        raise PolicyStoreRejected("activation signer does not match the policy-pinned provider key")
    unsigned = ActivationAcknowledgement(
        activation_id, policy.epoch, policy.digest, provider_id, signer.key_id, ""
    )
    signature = _b64(signer.sign(canonical_json(unsigned.payload()).encode("utf-8")))
    return ActivationAcknowledgement(
        activation_id, policy.epoch, policy.digest, provider_id, signer.key_id, signature
    )


def _verify_ack(
    ack: Mapping[str, Any],
    policy: WitnessPolicy,
    trusted_provider_keys: Mapping[str, Mapping[str, bytes]],
) -> None:
    try:
        provider_id = ack["provider_id"]
        key_id = ack["key_id"]
        if (
            ack["epoch"] != policy.epoch
            or ack["policy_digest"] != policy.digest
            or provider_id not in policy.providers
            or policy.providers[provider_id] != key_id
        ):
            raise PolicyStoreRejected("activation acknowledgement identity or policy mismatch")
        public_key = trusted_provider_keys.get(provider_id, {}).get(key_id)
        if public_key is None or _key_id(public_key) != key_id:
            raise PolicyStoreRejected("activation acknowledgement key is untrusted or revoked")
        unsigned = {key: ack[key] for key in (
            "schema_version", "purpose", "activation_id", "epoch",
            "policy_digest", "provider_id", "key_id",
        )}
        if unsigned["schema_version"] != 1 or unsigned["purpose"] != "cal.witness_policy.activation_ack":
            raise PolicyStoreRejected("unsupported activation acknowledgement schema or purpose")
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            _unb64(ack["signature"]), canonical_json(unsigned).encode("utf-8")
        )
    except PolicyStoreRejected:
        raise
    except (KeyError, TypeError, ValueError, InvalidSignature) as exc:
        raise PolicyStoreRejected(f"activation acknowledgement verification failed: {exc}") from exc


def _policy_from_payload(data: Mapping[str, Any]) -> WitnessPolicy:
    try:
        if data.get("schema_version") != 1:
            raise ValueError("unsupported policy schema")
        return WitnessPolicy.create(
            epoch=data["epoch"],
            providers=data["providers"],
            threshold=data["threshold"],
            predecessor_digest=data.get("predecessor_digest"),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PolicyStoreRejected(f"invalid persisted witness policy: {exc}") from exc


def _apply_event(state: dict[str, Any], event_type: str, payload: Mapping[str, Any]) -> None:
    """Replay structural state-machine invariants; cryptographic checks occur at ingress/recovery."""
    accepted: WitnessPolicy | None = state["accepted"]
    active: WitnessPolicy | None = state["active"]
    pending: dict[str, Any] | None = state["pending"]
    if event_type == "BOOTSTRAP":
        if accepted is not None or state["sequence"] != 0:
            raise PolicyStoreRejected("bootstrap is permitted only in an empty policy store")
        policy = _policy_from_payload(payload["policy"])
        if policy.epoch != 0 or policy.predecessor_digest is not None:
            raise PolicyStoreRejected("bootstrap must install the genesis policy at epoch zero")
        if payload.get("policy_digest") != policy.digest:
            raise PolicyStoreRejected("bootstrap policy digest mismatch")
        state["accepted"] = policy
        state["active"] = policy
    elif event_type == "POLICY_ACCEPTED":
        if accepted is None or active is None or pending is not None or accepted.digest != active.digest:
            raise PolicyStoreRejected("policy transition requires the active, non-pending predecessor")
        transition = PolicyTransition.from_bytes(canonical_json(payload["transition"]))
        policy = transition.policy
        if (
            transition.previous_digest != accepted.digest
            or policy.epoch != accepted.epoch + 1
            or policy.predecessor_digest != accepted.digest
            or payload.get("policy_digest") != policy.digest
        ):
            raise PolicyStoreRejected("accepted policy history contains a stale, skipped, or forked epoch")
        state["accepted"] = policy
        state["accepted_transition"] = transition.to_dict()
    elif event_type == "ACTIVATION_STARTED":
        if accepted is None or pending is not None or active is None:
            raise PolicyStoreRejected("activation cannot start: no accepted inactive policy is available or an activation is already pending")
        if accepted.digest == active.digest:
            raise PolicyStoreRejected("there is no newly accepted policy awaiting activation")
        if (
            payload.get("epoch") != accepted.epoch
            or payload.get("policy_digest") != accepted.digest
            or payload.get("threshold") != accepted.threshold
            or not isinstance(payload.get("activation_id"), str)
            or not payload["activation_id"]
        ):
            raise PolicyStoreRejected("activation start does not match the accepted policy")
        state["pending"] = {
            "activation_id": payload["activation_id"],
            "epoch": accepted.epoch,
            "policy_digest": accepted.digest,
            "threshold": accepted.threshold,
            "acks": {},
            "commands": {},
            "receipts": {},
        }
    elif event_type == "ACTIVATION_ACKNOWLEDGED":
        if pending is None:
            raise PolicyStoreRejected("activation acknowledgement has no pending activation")
        ack = payload.get("acknowledgement")
        if not isinstance(ack, dict):
            raise PolicyStoreRejected("activation acknowledgement record is incomplete")
        provider = ack.get("provider_id")
        if (
            ack.get("activation_id") != pending["activation_id"]
            or ack.get("epoch") != pending["epoch"]
            or ack.get("policy_digest") != pending["policy_digest"]
            or not isinstance(provider, str)
            or provider in pending["acks"]
        ):
            raise PolicyStoreRejected("stale, conflicting, or duplicate activation acknowledgement")
        pending["acks"][provider] = ack
    elif event_type == "PROVIDER_COMMAND_ISSUED":
        if pending is None or accepted is None:
            raise PolicyStoreRejected("provider command requires a pending activation")
        command = payload.get("command")
        if not isinstance(command, dict):
            raise PolicyStoreRejected("provider command record is incomplete")
        from .provider_policy import ProviderPolicyCommand
        ProviderPolicyCommand.from_dict(command)
        provider = command.get("provider_id")
        if (
            command.get("activation_id") != pending["activation_id"]
            or command.get("epoch") != accepted.epoch
            or command.get("policy_digest") != accepted.digest
            or provider not in accepted.providers
            or command.get("key_id") != accepted.providers.get(provider)
            or command.get("policy") != accepted.payload()
            or command.get("transition") != state["accepted_transition"]
            or not isinstance(command.get("command_digest"), str)
        ):
            raise PolicyStoreRejected("provider command identity or policy mismatch")
        existing = pending["commands"].get(provider)
        if existing is not None and existing != command:
            raise PolicyStoreRejected("conflicting provider command for activation")
        pending["commands"][provider] = command
    elif event_type == "PROVIDER_RECEIPT_RECORDED":
        if pending is None:
            raise PolicyStoreRejected("provider receipt has no pending activation")
        receipt = payload.get("receipt")
        if not isinstance(receipt, dict):
            raise PolicyStoreRejected("provider receipt record is incomplete")
        provider = receipt.get("provider_id")
        command = pending["commands"].get(provider)
        if (
            command is None
            or receipt.get("activation_id") != pending["activation_id"]
            or receipt.get("epoch") != pending["epoch"]
            or receipt.get("policy_digest") != pending["policy_digest"]
            or receipt.get("command_digest") != command.get("command_digest")
            or receipt.get("stage") not in ("RECEIVED", "ACTIVATED")
        ):
            raise PolicyStoreRejected("provider receipt is stale or does not match its command")
        stages = pending["receipts"].setdefault(provider, {})
        prior = stages.get(receipt["stage"])
        if prior is not None and prior != receipt:
            raise PolicyStoreRejected("provider equivocation: conflicting receipt for same stage")
        if prior is None:
            stages[receipt["stage"]] = receipt
    elif event_type == "ACTIVATION_FINALIZED":
        if pending is None or accepted is None:
            raise PolicyStoreRejected("activation finalization has no pending activation")
        providers = sorted(pending["acks"])
        if (
            payload.get("activation_id") != pending["activation_id"]
            or payload.get("epoch") != pending["epoch"]
            or payload.get("policy_digest") != pending["policy_digest"]
            or providers != payload.get("acknowledging_providers")
            or len(providers) < pending["threshold"]
        ):
            raise PolicyStoreRejected("activation finalization lacks the required matching quorum")
        state["active"] = accepted
        state["pending"] = None
    else:
        raise PolicyStoreRejected(f"unknown policy-store event type: {event_type}")
    state["sequence"] += 1


def _empty_state() -> dict[str, Any]:
    return {"sequence": 0, "accepted": None, "active": None, "pending": None, "accepted_transition": None}


class WitnessPolicyStore:
    """Transactional local policy history with explicit accepted/active separation."""

    def __init__(self, path: str | Path, *, timeout: float = 5.0):
        self.path = str(path)
        self._connection = sqlite3.connect(
            self.path, timeout=timeout, isolation_level=None, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = FULL")
        self._initialize()

    def _initialize(self) -> None:
        version = self._connection.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, _SCHEMA_VERSION):
            raise PolicyStoreRejected(f"unsupported policy-store schema version: {version}")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS policy_events (
                sequence INTEGER PRIMARY KEY,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE
            );
            CREATE TRIGGER IF NOT EXISTS policy_events_no_update
            BEFORE UPDATE ON policy_events BEGIN
                SELECT RAISE(ABORT, 'policy events are append-only');
            END;
            CREATE TRIGGER IF NOT EXISTS policy_events_no_delete
            BEFORE DELETE ON policy_events BEGIN
                SELECT RAISE(ABORT, 'policy events are append-only');
            END;
            """
        )
        self._connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "WitnessPolicyStore":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _events_and_state(self) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
        rows = self._connection.execute(
            "SELECT * FROM policy_events ORDER BY sequence"
        ).fetchall()
        events: list[dict[str, Any]] = []
        state = _empty_state()
        previous_hash = _GENESIS_HASH
        for expected, row in enumerate(rows, start=1):
            if row["sequence"] != expected or row["previous_hash"] != previous_hash:
                raise PolicyStoreRejected("policy event history is incomplete or divergent")
            try:
                payload = json.loads(row["payload_json"])
                if canonical_json(payload) != row["payload_json"]:
                    raise ValueError("non-canonical payload")
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise PolicyStoreRejected(f"malformed policy event payload: {exc}") from exc
            hash_payload = {
                "schema_version": _SCHEMA_VERSION,
                "sequence": expected,
                "event_type": row["event_type"],
                "payload": payload,
                "previous_hash": previous_hash,
            }
            event_hash = content_hash(hash_payload)
            if event_hash != row["event_hash"]:
                raise PolicyStoreRejected("policy event hash mismatch")
            _apply_event(state, row["event_type"], payload)
            events.append({
                "sequence": expected,
                "event_type": row["event_type"],
                "payload": payload,
                "previous_hash": previous_hash,
                "event_hash": event_hash,
            })
            previous_hash = event_hash
        return events, state, previous_hash

    def _append_locked(self, event_type: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        events, state, previous_hash = self._events_and_state()
        sequence = len(events) + 1
        payload_copy = json.loads(canonical_json(dict(payload)))
        _apply_event(state, event_type, payload_copy)
        event_hash = content_hash({
            "schema_version": _SCHEMA_VERSION,
            "sequence": sequence,
            "event_type": event_type,
            "payload": payload_copy,
            "previous_hash": previous_hash,
        })
        self._connection.execute(
            """INSERT INTO policy_events
               (sequence, event_type, payload_json, previous_hash, event_hash)
               VALUES (?, ?, ?, ?, ?)""",
            (sequence, event_type, canonical_json(payload_copy), previous_hash, event_hash),
        )
        return {"sequence": sequence, "event_type": event_type, "event_hash": event_hash}

    def _transaction(self, operation):
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            result = operation()
            self._connection.execute("COMMIT")
            return result
        except Exception:
            self._connection.execute("ROLLBACK")
            raise

    def bootstrap(self, policy: WitnessPolicy, *, bootstrap: bool = False) -> None:
        """Install an out-of-band trusted genesis policy; never an implicit reset."""
        if bootstrap is not True:
            raise PolicyStoreRejected("genesis policy installation requires explicit bootstrap=True")
        if policy.epoch != 0 or policy.predecessor_digest is not None:
            raise PolicyStoreRejected("bootstrap requires a genesis policy at epoch zero")
        self._transaction(lambda: self._append_locked(
            "BOOTSTRAP", {"policy": policy.payload(), "policy_digest": policy.digest}
        ))

    def accept_transition(
        self,
        transition: PolicyTransition,
        *,
        trusted_old_keys: Mapping[str, Mapping[str, bytes]],
        trusted_new_keys: Mapping[str, Mapping[str, bytes]],
    ) -> WitnessPolicy:
        """Verify dual quorum and atomically append exactly the next policy epoch."""
        def operation():
            _, state, _ = self._events_and_state()
            previous = state["accepted"]
            if previous is None:
                raise PolicyStoreRejected("policy store has no trusted genesis policy")
            if state["pending"] is not None or state["accepted"].digest != state["active"].digest:
                raise PolicyStoreRejected("cannot accept a new epoch while activation is incomplete")
            try:
                verify_policy_transition(
                    transition, previous=previous,
                    trusted_old_keys=trusted_old_keys, trusted_new_keys=trusted_new_keys,
                )
            except PolicyRejected as exc:
                raise PolicyStoreRejected(f"policy transition rejected: {exc}") from exc
            self._append_locked("POLICY_ACCEPTED", {
                "transition": transition.to_dict(),
                "policy_digest": transition.policy.digest,
            })
            return transition.policy
        return self._transaction(operation)

    def start_activation(self) -> str:
        """Create a durable activation attempt for the latest accepted, inactive epoch."""
        activation_id = str(uuid.uuid4())
        def operation():
            _, state, _ = self._events_and_state()
            policy = state["accepted"]
            if policy is None or state["active"] is None or policy.digest == state["active"].digest:
                raise PolicyStoreRejected("no accepted inactive policy is awaiting activation")
            self._append_locked("ACTIVATION_STARTED", {
                "activation_id": activation_id,
                "epoch": policy.epoch,
                "policy_digest": policy.digest,
                "threshold": policy.threshold,
            })
        self._transaction(operation)
        return activation_id

    def record_activation_acknowledgement(
        self,
        acknowledgement: ActivationAcknowledgement,
        *,
        trusted_provider_keys: Mapping[str, Mapping[str, bytes]],
    ) -> int:
        """Persist one authenticated provider acknowledgement; identical retries are rejected."""
        ack = acknowledgement.to_dict()
        def operation():
            _, state, _ = self._events_and_state()
            pending = state["pending"]
            policy = state["accepted"]
            if pending is None or policy is None:
                raise PolicyStoreRejected("there is no pending policy activation")
            if ack.get("activation_id") != pending["activation_id"]:
                raise PolicyStoreRejected("activation acknowledgement belongs to a stale attempt")
            _verify_ack(ack, policy, trusted_provider_keys)
            self._append_locked("ACTIVATION_ACKNOWLEDGED", {"acknowledgement": ack})
            _, updated, _ = self._events_and_state()
            return len(updated["pending"]["acks"])
        return self._transaction(operation)

    def finalize_activation(
        self,
        activation_id: str,
        *,
        trusted_provider_keys: Mapping[str, Mapping[str, bytes]],
    ) -> WitnessPolicy:
        """Atomically make the policy active only after its authenticated threshold replies."""
        def operation():
            _, state, _ = self._events_and_state()
            pending = state["pending"]
            policy = state["accepted"]
            if pending is None or policy is None or pending["activation_id"] != activation_id:
                raise PolicyStoreRejected("activation ID is absent, stale, or conflicting")
            for ack in pending["acks"].values():
                _verify_ack(ack, policy, trusted_provider_keys)
            providers = sorted(pending["acks"])
            if len(providers) < pending["threshold"]:
                raise PolicyStoreRejected("provider activation quorum not met; previous policy remains active")
            self._append_locked("ACTIVATION_FINALIZED", {
                "activation_id": activation_id,
                "epoch": policy.epoch,
                "policy_digest": policy.digest,
                "acknowledging_providers": providers,
            })
            return policy
        return self._transaction(operation)

    def get_accepted_policy(self) -> WitnessPolicy | None:
        """Return the latest accepted policy, which may still be inactive."""
        _, state, _ = self._events_and_state()
        return state["accepted"]

    def get_active_policy(self) -> WitnessPolicy | None:
        """Return only the policy whose activation threshold was durably finalized."""
        _, state, _ = self._events_and_state()
        return state["active"]

    def status(self) -> dict[str, Any]:
        """Return the structurally verified durable state; pending means old policy remains active."""
        _, state, head_hash = self._events_and_state()
        accepted = state["accepted"]
        active = state["active"]
        pending = state["pending"]
        return {
            "accepted_epoch": accepted.epoch if accepted else None,
            "accepted_digest": accepted.digest if accepted else None,
            "active_epoch": active.epoch if active else None,
            "active_digest": active.digest if active else None,
            "activation_status": "ACTIVATING" if pending else "ACCEPTED_PENDING_ACTIVATION" if accepted and active and accepted.digest != active.digest else "ACTIVE" if active else "UNINITIALIZED",
            "activation_id": pending["activation_id"] if pending else None,
            "activation_acknowledgements": len(pending["acks"]) if pending else 0,
            "provider_commands": len(pending["commands"]) if pending else 0,
            "provider_received_receipts": sum("RECEIVED" in stages for stages in pending["receipts"].values()) if pending else 0,
            "provider_activated_receipts": sum("ACTIVATED" in stages for stages in pending["receipts"].values()) if pending else 0,
            "activation_threshold": pending["threshold"] if pending else None,
            "event_count": state["sequence"],
            "history_head_hash": head_hash,
        }

    def export_history(self) -> bytes:
        """Export canonical, hash-chained policy events for offline verification and recovery."""
        events, _, head_hash = self._events_and_state()
        return canonical_json({
            "schema_version": 1,
            "events": events,
            "history_head_hash": head_hash,
        }).encode("utf-8")

    @classmethod
    def verify_history(
        cls,
        raw: bytes | str,
        *,
        trusted_genesis_policy: WitnessPolicy,
        trusted_provider_keys_by_digest: Mapping[str, Mapping[str, Mapping[str, bytes]]],
    ) -> dict[str, Any]:
        """Cryptographically verify the complete exported policy/activation history."""
        try:
            decoded = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            document = json.loads(decoded)
            if canonical_json(document) != decoded:
                raise ValueError("history export is not canonical JSON")
            if not isinstance(document, dict) or document.get("schema_version") != 1:
                raise ValueError("unsupported policy history schema")
            records = document["events"]
            if not isinstance(records, list) or not records:
                raise ValueError("policy history is empty or incomplete")
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, KeyError, ValueError) as exc:
            raise PolicyStoreRejected(f"malformed policy history export: {exc}") from exc
        state = _empty_state()
        previous_hash = _GENESIS_HASH
        for sequence, record in enumerate(records, start=1):
            try:
                if record["sequence"] != sequence or record["previous_hash"] != previous_hash:
                    raise ValueError("policy history sequence or predecessor hash mismatch")
                event_type = record["event_type"]
                payload = record["payload"]
                expected_hash = content_hash({
                    "schema_version": _SCHEMA_VERSION,
                    "sequence": sequence,
                    "event_type": event_type,
                    "payload": payload,
                    "previous_hash": previous_hash,
                })
                if record["event_hash"] != expected_hash:
                    raise ValueError("policy history event hash mismatch")
                if event_type == "BOOTSTRAP":
                    candidate = _policy_from_payload(payload["policy"])
                    if candidate.digest != trusted_genesis_policy.digest:
                        raise ValueError("genesis policy does not match the externally trusted policy")
                elif event_type == "POLICY_ACCEPTED":
                    transition = PolicyTransition.from_bytes(canonical_json(payload["transition"]))
                    previous = state["accepted"]
                    if previous is None:
                        raise ValueError("policy transition precedes bootstrap")
                    pins_old = trusted_provider_keys_by_digest.get(previous.digest, {})
                    pins_new = trusted_provider_keys_by_digest.get(transition.policy.digest, {})
                    verify_policy_transition(
                        transition, previous=previous,
                        trusted_old_keys=pins_old, trusted_new_keys=pins_new,
                    )
                elif event_type == "PROVIDER_RECEIPT_RECORDED":
                    from .provider_policy import verify_provider_receipt
                    policy = state["accepted"]
                    if policy is None:
                        raise ValueError("provider receipt precedes policy")
                    pins = trusted_provider_keys_by_digest.get(policy.digest, {})
                    verify_provider_receipt(
                        payload["receipt"], policy=policy,
                        trusted_provider_keys=pins,
                    )
                elif event_type == "ACTIVATION_ACKNOWLEDGED":
                    policy = state["accepted"]
                    if policy is None:
                        raise ValueError("activation acknowledgement precedes policy")
                    pins = trusted_provider_keys_by_digest.get(policy.digest, {})
                    _verify_ack(payload["acknowledgement"], policy, pins)
                _apply_event(state, event_type, payload)
                previous_hash = expected_hash
            except (KeyError, TypeError, ValueError, PolicyRejected) as exc:
                raise PolicyStoreRejected(f"policy history rejected at event {sequence}: {exc}") from exc
        if document.get("history_head_hash") != previous_hash:
            raise PolicyStoreRejected("policy history head hash mismatch")
        accepted = state["accepted"]
        active = state["active"]
        pending = state["pending"]
        return {
            "valid": True,
            "event_count": state["sequence"],
            "history_head_hash": previous_hash,
            "accepted_epoch": accepted.epoch if accepted else None,
            "accepted_digest": accepted.digest if accepted else None,
            "active_epoch": active.epoch if active else None,
            "active_digest": active.digest if active else None,
            "activation_status": "ACTIVATING" if pending else "ACCEPTED_PENDING_ACTIVATION" if accepted and active and accepted.digest != active.digest else "ACTIVE" if active else "UNINITIALIZED",
            "pending_activation_id": pending["activation_id"] if pending else None,
            "pending_acknowledgements": len(pending["acks"]) if pending else 0,
            "pending_provider_commands": len(pending["commands"]) if pending else 0,
            "pending_provider_activated_receipts": sum("ACTIVATED" in stages for stages in pending["receipts"].values()) if pending else 0,
        }

    @classmethod
    def restore_history(
        cls,
        path: str | Path,
        raw: bytes | str,
        *,
        trusted_genesis_policy: WitnessPolicy,
        trusted_provider_keys_by_digest: Mapping[str, Mapping[str, Mapping[str, bytes]]],
    ) -> dict[str, Any]:
        """Restore into a new database only after full cryptographic history verification."""
        target = Path(path)
        if target.exists():
            raise PolicyStoreRejected("policy recovery destination already exists")
        verified = cls.verify_history(
            raw, trusted_genesis_policy=trusted_genesis_policy,
            trusted_provider_keys_by_digest=trusted_provider_keys_by_digest,
        )
        document = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        store = None
        try:
            store = cls(target)
            def operation():
                for record in document["events"]:
                    store._append_locked(record["event_type"], record["payload"])
                    inserted = store._connection.execute(
                        "SELECT event_hash FROM policy_events WHERE sequence = ?",
                        (record["sequence"],),
                    ).fetchone()
                    if inserted is None or inserted["event_hash"] != record["event_hash"]:
                        raise PolicyStoreRejected("restored policy history hash changed during import")
            store._transaction(operation)
            restored = store.status()
            if restored["history_head_hash"] != verified["history_head_hash"]:
                raise PolicyStoreRejected("restored policy history does not match verified source")
            return restored
        except Exception:
            if store is not None:
                store.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.unlink(str(target) + suffix)
                except FileNotFoundError:
                    pass
            raise
        finally:
            if store is not None:
                try:
                    store.close()
                except sqlite3.Error:
                    pass
