"""Provider-facing witness-policy installation and receipt protocol (CAL-017).

CAL records authenticated provider statements; it cannot infer remote state from
a timeout or prove that an unresponsive provider installed a policy.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .anchoring import Ed25519Signer, _key_id
from .contracts import canonical_json, content_hash
from .policy_store import PolicyStoreRejected, WitnessPolicyStore
from .witness_policy import PolicyTransition, WitnessPolicy, verify_policy_transition


def _encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _decode(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise PolicyStoreRejected("invalid provider receipt signature encoding") from exc


@dataclass(frozen=True, slots=True)
class ProviderPolicyCommand:
    """Canonical, idempotent instruction to install one exact policy at one provider."""

    activation_id: str
    epoch: int
    policy_digest: str
    predecessor_digest: str
    provider_id: str
    key_id: str
    policy_payload: Mapping[str, Any]
    transition: Mapping[str, Any]

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "purpose": "cal.witness_policy.install",
            "activation_id": self.activation_id,
            "epoch": self.epoch,
            "policy_digest": self.policy_digest,
            "predecessor_digest": self.predecessor_digest,
            "provider_id": self.provider_id,
            "key_id": self.key_id,
            "policy": dict(self.policy_payload),
            "transition": dict(self.transition),
        }

    @property
    def command_digest(self) -> str:
        return content_hash(self.payload())

    def to_dict(self) -> dict[str, Any]:
        return {**self.payload(), "command_digest": self.command_digest}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProviderPolicyCommand":
        try:
            if data.get("schema_version") != 1 or data.get("purpose") != "cal.witness_policy.install":
                raise ValueError("unsupported provider command schema or purpose")
            result = cls(
                activation_id=data["activation_id"],
                epoch=data["epoch"],
                policy_digest=data["policy_digest"],
                predecessor_digest=data["predecessor_digest"],
                provider_id=data["provider_id"],
                key_id=data["key_id"],
                policy_payload=data["policy"],
                transition=data["transition"],
            )
            policy = WitnessPolicy.create(
                epoch=result.epoch, providers=result.policy_payload["providers"],
                threshold=result.policy_payload["threshold"],
                predecessor_digest=result.policy_payload.get("predecessor_digest"),
            )
            transition = PolicyTransition.from_bytes(canonical_json(dict(result.transition)))
            if (
                policy.digest != result.policy_digest
                or transition.policy.digest != policy.digest
                or transition.previous_digest != result.predecessor_digest
                or result.policy_payload != policy.payload()
            ):
                raise ValueError("provider command policy or transition proof mismatch")
            if result.command_digest != data.get("command_digest"):
                raise ValueError("provider command digest mismatch")
            return result
        except (KeyError, TypeError, ValueError) as exc:
            raise PolicyStoreRejected(f"invalid provider policy command: {exc}") from exc


@dataclass(frozen=True, slots=True)
class ProviderPolicyReceipt:
    """Provider-signed statement about receipt/validation or activation of a command."""

    activation_id: str
    epoch: int
    policy_digest: str
    command_digest: str
    provider_id: str
    key_id: str
    stage: str
    signature: str

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "purpose": "cal.witness_policy.provider_receipt",
            "activation_id": self.activation_id,
            "epoch": self.epoch,
            "policy_digest": self.policy_digest,
            "command_digest": self.command_digest,
            "provider_id": self.provider_id,
            "key_id": self.key_id,
            "stage": self.stage,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.payload(), "signature": self.signature}

    @classmethod
    def create(
        cls, command: ProviderPolicyCommand, stage: str, signer: Ed25519Signer
    ) -> "ProviderPolicyReceipt":
        if stage not in ("RECEIVED", "ACTIVATED"):
            raise PolicyStoreRejected("provider receipt stage must be RECEIVED or ACTIVATED")
        if signer.key_id != command.key_id:
            raise PolicyStoreRejected("provider receipt signer does not match command key pin")
        unsigned = cls(
            command.activation_id, command.epoch, command.policy_digest,
            command.command_digest, command.provider_id, command.key_id, stage, "",
        )
        signature = _encode(signer.sign(canonical_json(unsigned.payload()).encode("utf-8")))
        return cls(
            unsigned.activation_id, unsigned.epoch, unsigned.policy_digest,
            unsigned.command_digest, unsigned.provider_id, unsigned.key_id,
            unsigned.stage, signature,
        )


def verify_provider_receipt(
    receipt: ProviderPolicyReceipt | Mapping[str, Any],
    *,
    policy: WitnessPolicy,
    trusted_provider_keys: Mapping[str, Mapping[str, bytes]],
    command: ProviderPolicyCommand | Mapping[str, Any] | None = None,
) -> ProviderPolicyReceipt:
    """Authenticate a receipt and, when supplied, bind it to the exact issued command."""
    data = receipt.to_dict() if isinstance(receipt, ProviderPolicyReceipt) else dict(receipt)
    try:
        provider = data["provider_id"]
        key_id = data["key_id"]
        if (
            data["schema_version"] != 1
            or data["purpose"] != "cal.witness_policy.provider_receipt"
            or data["epoch"] != policy.epoch
            or data["policy_digest"] != policy.digest
            or provider not in policy.providers
            or policy.providers[provider] != key_id
            or data["stage"] not in ("RECEIVED", "ACTIVATED")
        ):
            raise PolicyStoreRejected("provider receipt identity, stage, or policy mismatch")
        public_key = trusted_provider_keys.get(provider, {}).get(key_id)
        if public_key is None or _key_id(public_key) != key_id:
            raise PolicyStoreRejected("provider receipt key is untrusted or revoked")
        if command is not None:
            cmd = command if isinstance(command, ProviderPolicyCommand) else ProviderPolicyCommand.from_dict(command)
            if (
                data["activation_id"] != cmd.activation_id
                or data["command_digest"] != cmd.command_digest
                or provider != cmd.provider_id
                or key_id != cmd.key_id
            ):
                raise PolicyStoreRejected("provider receipt does not match the issued command")
        unsigned = {key: data[key] for key in (
            "schema_version", "purpose", "activation_id", "epoch", "policy_digest",
            "command_digest", "provider_id", "key_id", "stage",
        )}
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            _decode(data["signature"]), canonical_json(unsigned).encode("utf-8")
        )
        return ProviderPolicyReceipt(
            data["activation_id"], data["epoch"], data["policy_digest"],
            data["command_digest"], provider, key_id, data["stage"], data["signature"],
        )
    except PolicyStoreRejected:
        raise
    except (KeyError, TypeError, ValueError, InvalidSignature) as exc:
        raise PolicyStoreRejected(f"provider receipt verification failed: {exc}") from exc




def verify_provider_command(
    command: ProviderPolicyCommand | Mapping[str, Any],
    *,
    previous_policy: WitnessPolicy,
    provider_id: str,
    trusted_old_keys: Mapping[str, Mapping[str, bytes]],
    trusted_new_keys: Mapping[str, Mapping[str, bytes]],
) -> WitnessPolicy:
    """Provider-side verification of policy content and dual-quorum authorization."""
    cmd = command if isinstance(command, ProviderPolicyCommand) else ProviderPolicyCommand.from_dict(command)
    if cmd.provider_id != provider_id:
        raise PolicyStoreRejected("provider command is addressed to a different provider")
    if cmd.predecessor_digest != previous_policy.digest:
        raise PolicyStoreRejected("provider command predecessor does not match installed policy")
    transition = PolicyTransition.from_bytes(canonical_json(dict(cmd.transition)))
    policy = verify_policy_transition(
        transition, previous=previous_policy,
        trusted_old_keys=trusted_old_keys, trusted_new_keys=trusted_new_keys,
    )
    if (
        policy.digest != cmd.policy_digest
        or policy.payload() != dict(cmd.policy_payload)
        or policy.providers.get(provider_id) != cmd.key_id
    ):
        raise PolicyStoreRejected("provider command policy or provider key does not match proof")
    return policy

class ProviderPolicyAdapter(Protocol):
    """Provider integration contract.

    install_policy must be idempotent for the same command_digest and activation_id.
    get_policy_receipt returns the latest signed stage or None when no receipt is
    currently available. Network errors are propagated, not interpreted as rejection.
    """

    def install_policy(self, command: ProviderPolicyCommand) -> ProviderPolicyReceipt: ...

    def get_policy_receipt(
        self, command: ProviderPolicyCommand
    ) -> ProviderPolicyReceipt | None: ...


class ProviderPolicyCoordinator:
    """Persist outbound commands and authenticated provider receipts in CAL history."""

    def __init__(
        self,
        store: WitnessPolicyStore,
        *,
        trusted_provider_keys: Mapping[str, Mapping[str, bytes]],
    ):
        self.store = store
        self.trusted_provider_keys = trusted_provider_keys

    def issue_commands(self) -> list[ProviderPolicyCommand]:
        """Persist one stable command per target provider before any network delivery."""
        _, state, _ = self.store._events_and_state()
        pending = state["pending"]
        policy = state["accepted"]
        if pending is None or policy is None:
            raise PolicyStoreRejected("provider distribution requires a pending policy activation")
        commands = []
        for provider, key_id in sorted(policy.providers.items()):
            command = ProviderPolicyCommand(
                pending["activation_id"], policy.epoch, policy.digest,
                policy.predecessor_digest or "", provider, key_id,
                policy.payload(), state["accepted_transition"],
            )
            existing = pending["commands"].get(provider)
            if existing is not None:
                existing_command = ProviderPolicyCommand.from_dict(existing)
                if existing_command.command_digest != command.command_digest:
                    raise PolicyStoreRejected("provider command changed during retry")
            else:
                self.store._transaction(lambda cmd=command: self.store._append_locked(
                    "PROVIDER_COMMAND_ISSUED", {"command": cmd.to_dict()}
                ))
            commands.append(command)
        return commands

    def record_receipt(self, receipt: ProviderPolicyReceipt) -> int:
        """Verify and persist a provider receipt; exact duplicate delivery is idempotent."""
        _, state, _ = self.store._events_and_state()
        pending = state["pending"]
        policy = state["accepted"]
        if pending is None or policy is None:
            raise PolicyStoreRejected("provider receipt has no pending activation")
        command_data = pending["commands"].get(receipt.provider_id)
        if command_data is None:
            raise PolicyStoreRejected("provider receipt has no previously issued command")
        verify_provider_receipt(
            receipt, policy=policy, trusted_provider_keys=self.trusted_provider_keys,
            command=command_data,
        )
        receipt_data = receipt.to_dict()
        existing = pending["receipts"].get(receipt.provider_id, {}).get(receipt.stage)
        if existing is not None:
            if existing == receipt_data:
                return self.status()["activated_receipts"]
            raise PolicyStoreRejected("provider equivocation: conflicting receipt for same stage")
        self.store._transaction(lambda: self.store._append_locked(
            "PROVIDER_RECEIPT_RECORDED", {"receipt": receipt_data}
        ))
        return self.status()["activated_receipts"]

    def deliver(self, adapter: ProviderPolicyAdapter) -> dict[str, int]:
        """Issue commands durably, then deliver; safe to rerun after timeout or restart."""
        commands = self.issue_commands()
        for command in commands:
            receipt = adapter.install_policy(command)
            self.record_receipt(receipt)
        return self.status()

    def reconcile(self, adapter: ProviderPolicyAdapter) -> dict[str, int]:
        """Poll all issued commands and record receipts; None means unknown/pending, not failure."""
        commands = self.issue_commands()
        for command in commands:
            receipt = adapter.get_policy_receipt(command)
            if receipt is not None:
                self.record_receipt(receipt)
        return self.status()

    def finalize(self, activation_id: str) -> WitnessPolicy:
        """Require provider ACTIVATED receipt quorum, then CAL-016's signed ack quorum."""
        _, replayed, _ = self.store._events_and_state()
        pending = replayed["pending"]
        if pending is None or pending["activation_id"] != activation_id:
            raise PolicyStoreRejected("provider reconciliation activation ID is absent or stale")
        activated = {
            provider for provider, stages in pending["receipts"].items()
            if "ACTIVATED" in stages
        }
        acknowledged = set(pending["acks"])
        jointly_confirmed = activated & acknowledged
        if len(jointly_confirmed) < pending["threshold"]:
            raise PolicyStoreRejected(
                "matching provider activation and CAL acknowledgement quorum not met; "
                "previous policy remains active"
            )
        return self.store.finalize_activation(
            activation_id, trusted_provider_keys=self.trusted_provider_keys
        )

    def status(self) -> dict[str, int]:
        _, state, _ = self.store._events_and_state()
        pending = state["pending"]
        if pending is None:
            return {
                "issued_commands": 0, "received_receipts": 0,
                "activated_receipts": 0, "threshold": 0,
            }
        return {
            "issued_commands": len(pending["commands"]),
            "received_receipts": sum("RECEIVED" in item for item in pending["receipts"].values()),
            "activated_receipts": sum("ACTIVATED" in item for item in pending["receipts"].values()),
            "threshold": pending["threshold"],
        }
