"""Authenticated witness-provider policy epochs and quorum transitions (CAL-015)."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .anchoring import Ed25519Signer, _key_id
from .contracts import canonical_json, content_hash


class PolicyRejected(ValueError):
    """A witness policy or policy transition fails its authenticated trust contract."""


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _decode(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise PolicyRejected("invalid policy signature encoding") from exc


@dataclass(frozen=True, slots=True)
class WitnessPolicy:
    """Canonical provider membership and threshold at one monotonically increasing epoch."""

    schema_version: int
    epoch: int
    providers: Mapping[str, str]
    threshold: int
    predecessor_digest: str | None

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "epoch": self.epoch,
            "providers": dict(sorted(self.providers.items())),
            "threshold": self.threshold,
            "predecessor_digest": self.predecessor_digest,
        }

    @property
    def digest(self) -> str:
        return content_hash(self.payload())

    @classmethod
    def create(
        cls,
        *,
        epoch: int,
        providers: Mapping[str, str],
        threshold: int,
        predecessor_digest: str | None = None,
    ) -> "WitnessPolicy":
        normalized = dict(sorted(providers.items()))
        if isinstance(epoch, bool) or not isinstance(epoch, int) or epoch < 0:
            raise ValueError("policy epoch must be a non-negative integer")
        if not normalized or any(not p.strip() or not k.strip() for p, k in normalized.items()):
            raise ValueError("policy providers and key IDs must be non-empty")
        if len(set(normalized.values())) != len(normalized):
            raise ValueError("provider signing keys must be unique")
        if isinstance(threshold, bool) or not isinstance(threshold, int) or not 1 <= threshold <= len(normalized):
            raise ValueError("policy threshold must be within provider membership")
        if epoch == 0 and predecessor_digest is not None:
            raise ValueError("genesis policy cannot have a predecessor")
        if epoch > 0 and (not isinstance(predecessor_digest, str) or len(predecessor_digest) != 64):
            raise ValueError("non-genesis policy requires a predecessor digest")
        return cls(1, epoch, normalized, threshold, predecessor_digest)


@dataclass(frozen=True, slots=True)
class PolicyTransition:
    """Old-policy authorization and new-policy acceptance of one exact policy digest."""

    previous_digest: str
    policy: WitnessPolicy
    old_authorizations: Mapping[str, str]
    new_acceptances: Mapping[str, str]

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "previous_digest": self.previous_digest,
            "policy": self.policy.payload(),
            "policy_digest": self.policy.digest,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.payload(),
            "old_authorizations": dict(sorted(self.old_authorizations.items())),
            "new_acceptances": dict(sorted(self.new_acceptances.items())),
        }

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict()).encode("utf-8")

    @classmethod
    def from_bytes(cls, raw: bytes | str) -> "PolicyTransition":
        try:
            decoded = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            data = json.loads(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
            raise PolicyRejected(f"malformed policy transition: {exc}") from exc
        if canonical_json(data) != decoded:
            raise PolicyRejected("policy transition is not canonical JSON")
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            raise PolicyRejected("unsupported policy transition schema")
        raw_policy = data.get("policy")
        if not isinstance(raw_policy, dict):
            raise PolicyRejected("policy transition requires a policy object")
        try:
            if raw_policy.get("schema_version") != 1:
                raise ValueError("unsupported witness policy schema")
            policy = WitnessPolicy.create(
                epoch=raw_policy["epoch"],
                providers=raw_policy["providers"],
                threshold=raw_policy["threshold"],
                predecessor_digest=raw_policy.get("predecessor_digest"),
            )
            old = data["old_authorizations"]
            new = data["new_acceptances"]
            if not isinstance(old, dict) or not isinstance(new, dict):
                raise ValueError("signature collections must be objects")
            if any(not isinstance(k, str) or not isinstance(v, str) for k, v in [*old.items(), *new.items()]):
                raise ValueError("signature entries must be strings")
            result = cls(data["previous_digest"], policy, old, new)
        except (KeyError, TypeError, ValueError) as exc:
            raise PolicyRejected(f"malformed policy transition fields: {exc}") from exc
        if data.get("policy_digest") != policy.digest:
            raise PolicyRejected("policy transition digest mismatch")
        return result


def create_policy_transition(
    previous: WitnessPolicy,
    policy: WitnessPolicy,
    *,
    old_signers: Mapping[str, Ed25519Signer],
    new_signers: Mapping[str, Ed25519Signer],
) -> PolicyTransition:
    if policy.epoch != previous.epoch + 1 or policy.predecessor_digest != previous.digest:
        raise PolicyRejected("policy transition must extend exactly the previous epoch and digest")
    payload = {
        "schema_version": 1,
        "previous_digest": previous.digest,
        "policy": policy.payload(),
        "policy_digest": policy.digest,
    }
    message = canonical_json(payload).encode("utf-8")
    old = {
        provider: _b64(signer.sign(message))
        for provider, signer in old_signers.items()
        if provider in previous.providers and signer.key_id == previous.providers[provider]
    }
    new = {
        provider: _b64(signer.sign(message))
        for provider, signer in new_signers.items()
        if provider in policy.providers and signer.key_id == policy.providers[provider]
    }
    transition = PolicyTransition(previous.digest, policy, old, new)
    return transition


def verify_policy_transition(
    transition: PolicyTransition,
    *,
    previous: WitnessPolicy,
    trusted_old_keys: Mapping[str, Mapping[str, bytes]],
    trusted_new_keys: Mapping[str, Mapping[str, bytes]],
    require_signatures: bool = True,
) -> WitnessPolicy:
    policy = transition.policy
    if policy.schema_version != 1 or previous.schema_version != 1:
        raise PolicyRejected("unsupported witness policy schema version")
    try:
        WitnessPolicy.create(
            epoch=policy.epoch, providers=policy.providers, threshold=policy.threshold,
            predecessor_digest=policy.predecessor_digest,
        )
        WitnessPolicy.create(
            epoch=previous.epoch, providers=previous.providers, threshold=previous.threshold,
            predecessor_digest=previous.predecessor_digest,
        )
    except (TypeError, ValueError) as exc:
        raise PolicyRejected(f"malformed witness policy: {exc}") from exc
    if transition.previous_digest != previous.digest:
        raise PolicyRejected("transition predecessor digest does not match trusted policy")
    if policy.epoch != previous.epoch + 1 or policy.predecessor_digest != previous.digest:
        raise PolicyRejected("policy epoch rollback, skip, or fork rejected")
    if transition.payload()["policy_digest"] != policy.digest:
        raise PolicyRejected("policy transition digest mismatch")
    message = canonical_json(transition.payload()).encode("utf-8")

    def accepted(signatures: Mapping[str, str], pins: Mapping[str, Mapping[str, bytes]],
                 membership: Mapping[str, str]) -> set[str]:
        valid: set[str] = set()
        for provider, signature in signatures.items():
            key_id = membership.get(provider)
            public = pins.get(provider, {}).get(key_id) if key_id else None
            if public is None or _key_id(public) != key_id:
                continue
            try:
                Ed25519PublicKey.from_public_bytes(public).verify(_decode(signature), message)
            except (InvalidSignature, ValueError, TypeError):
                continue
            valid.add(provider)
        return valid

    old_valid = accepted(transition.old_authorizations, trusted_old_keys, previous.providers)
    new_valid = accepted(transition.new_acceptances, trusted_new_keys, policy.providers)
    if require_signatures and len(old_valid) < previous.threshold:
        raise PolicyRejected("old policy authorization quorum not met")
    if require_signatures and len(new_valid) < policy.threshold:
        raise PolicyRejected("new policy acceptance quorum not met")
    if not require_signatures and (len(transition.old_authorizations) < previous.threshold
                                   or len(transition.new_acceptances) < policy.threshold):
        raise PolicyRejected("transition signer quorum count not met")
    return policy
