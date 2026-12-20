"""Version-bound authorization and human-override controls for CAL-003.

This is an in-memory policy prototype. Principal identities and grants are trusted
configuration supplied by the host; this module does not authenticate people or
provide durable, signed, non-repudiable audit storage.
"""
from __future__ import annotations

import base64
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .contracts import Verdict, content_hash


@dataclass(frozen=True, slots=True)
class VersionManifest:
    contract_version: str
    task_version: str
    model_version: str
    software_version: str
    policy_version: str
    verifier_version: str

    def __post_init__(self) -> None:
        if any(not value.strip() for value in asdict(self).values()):
            raise ValueError("all version identifiers must be non-empty")

    @property
    def manifest_hash(self) -> str:
        return content_hash(asdict(self))


@dataclass(frozen=True, slots=True)
class AuthorizationGrant:
    principal_id: str
    operations: frozenset[str]
    scopes: frozenset[str]

    def __post_init__(self) -> None:
        if not self.principal_id.strip():
            raise ValueError("principal_id must not be empty")
        if not self.operations or not self.scopes:
            raise ValueError("grants require at least one operation and scope")
        if any(not item.strip() for item in self.operations | self.scopes):
            raise ValueError("operation and scope entries must not be empty")


@dataclass(frozen=True, slots=True)
class AuthorizationEvent:
    sequence: int
    task_id: str
    operation: str
    input_hash: str
    manifest_hash: str
    principal_id: str
    action: str
    scope: str
    authorized: bool
    reason: str
    previous_event_hash: str | None
    authority_id: str
    event_hash: str
    signature_b64: str


def verify_authorization_event_signature(
    event: AuthorizationEvent, trusted_public_keys: Mapping[str, bytes]
) -> bool:
    """Verify the event hash and its independently pinned Ed25519 authority signature."""
    public_key = trusted_public_keys.get(event.authority_id)
    if not isinstance(public_key, bytes) or len(public_key) != 32:
        return False
    if not isinstance(event.signature_b64, str) or not event.signature_b64:
        return False
    payload = {
        "sequence": event.sequence, "task_id": event.task_id,
        "operation": event.operation, "input_hash": event.input_hash,
        "manifest_hash": event.manifest_hash, "principal_id": event.principal_id,
        "action": event.action, "scope": event.scope, "authorized": event.authorized,
        "reason": event.reason, "previous_event_hash": event.previous_event_hash,
        "authority_id": event.authority_id,
    }
    if content_hash(payload) != event.event_hash:
        return False
    try:
        signature = base64.b64decode(event.signature_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, event.event_hash.encode("ascii"))
        return True
    except (ValueError, TypeError, InvalidSignature):
        return False


class AuthorizationDenied(PermissionError):
    """Raised when a requested action lacks an exact scoped authorization."""


class AuthorizationService:
    """Fail-closed authorization against an explicit, host-supplied grant registry."""

    def __init__(
        self,
        grants: Mapping[str, AuthorizationGrant],
        *,
        authority_id: str = "",
        signing_key: Ed25519PrivateKey | None = None,
        trusted_public_keys: Mapping[str, bytes] | None = None,
    ):
        self._grants = dict(grants)
        self._authority_id = authority_id
        self._signing_key = signing_key
        self._trusted_public_keys = dict(trusted_public_keys or {})
        if signing_key is not None:
            if not authority_id.strip():
                raise ValueError("a signing authorization authority requires a non-empty authority_id")
            pinned = self._trusted_public_keys.get(authority_id)
            expected = signing_key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
            if pinned != expected:
                raise ValueError("signing authority public key must be independently supplied in trusted_public_keys")
        if any(not isinstance(key, bytes) or len(key) != 32 for key in self._trusted_public_keys.values()):
            raise ValueError("trusted authority public keys must be raw 32-byte Ed25519 keys")
        if any(key != grant.principal_id for key, grant in self._grants.items()):
            raise ValueError("grant registry keys must match principal IDs")
        self._events: list[AuthorizationEvent] = []

    @property
    def authority_id(self) -> str:
        """Identifier of the configured signing authority."""
        return self._authority_id

    @property
    def trusted_public_keys(self) -> Mapping[str, bytes]:
        """Defensive snapshot of independently provisioned authority trust pins."""
        return dict(self._trusted_public_keys)

    def verify_event(self, event: AuthorizationEvent) -> bool:
        return verify_authorization_event_signature(event, self._trusted_public_keys)

    @property
    def grants(self) -> Mapping[str, AuthorizationGrant]:
        """Return a defensive snapshot of the host-configured grant registry.

        This read-only compatibility surface lets adapters pass the explicit
        grants to an isolated CAL service process without exposing mutable
        internal authorization state.
        """
        return dict(self._grants)

    @property
    def events(self) -> tuple[AuthorizationEvent, ...]:
        return tuple(self._events)

    def restore_events(self, events: tuple[AuthorizationEvent, ...]) -> None:
        """Restore a persisted authorization chain after validating its full history.

        Restoration is permitted only into a fresh service. This public method
        keeps persistence adapters from mutating the private event list and
        rejects discontinuous or modified event histories.
        """
        if self._events:
            raise RuntimeError("authorization events can only be restored into an empty service")
        restored = tuple(events)
        previous: str | None = None
        for index, event in enumerate(restored):
            if not isinstance(event, AuthorizationEvent):
                raise TypeError("restored authorization history must contain AuthorizationEvent values")
            payload = {
                "sequence": event.sequence,
                "task_id": event.task_id,
                "operation": event.operation,
                "input_hash": event.input_hash,
                "manifest_hash": event.manifest_hash,
                "principal_id": event.principal_id,
                "action": event.action,
                "scope": event.scope,
                "authorized": event.authorized,
                "reason": event.reason,
                "previous_event_hash": event.previous_event_hash,
                "authority_id": event.authority_id,
            }
            if event.sequence != index or event.previous_event_hash != previous:
                raise ValueError("persisted CAL authorization chain is discontinuous")
            if content_hash(payload) != event.event_hash:
                raise ValueError("persisted CAL authorization event hash is invalid")
            if not verify_authorization_event_signature(event, self._trusted_public_keys):
                raise ValueError("persisted CAL authorization event signature is invalid")
            previous = event.event_hash
        self._events.extend(restored)

    def authorize(
        self,
        *,
        task_id: str,
        operation: str,
        input_hash: str,
        manifest: VersionManifest,
        principal_id: str,
        action: str,
        scope: str,
    ) -> AuthorizationEvent:
        grant = self._grants.get(principal_id)
        allowed = bool(
            grant
            and operation in grant.operations
            and scope in grant.scopes
            and task_id.strip()
            and action.strip()
            and input_hash.strip()
        )
        reason = (
            "Exact principal, operation, and scope grant matched."
            if allowed
            else "No matching authorization grant; request denied."
        )
        payload = {
            "sequence": len(self._events),
            "task_id": task_id,
            "operation": operation,
            "input_hash": input_hash,
            "manifest_hash": manifest.manifest_hash,
            "principal_id": principal_id,
            "action": action,
            "scope": scope,
            "authorized": allowed,
            "reason": reason,
            "previous_event_hash": (
                self._events[-1].event_hash if self._events else None
            ),
            "authority_id": self._authority_id,
        }
        event_hash = content_hash(payload)
        signature_b64 = (
            base64.b64encode(self._signing_key.sign(event_hash.encode("ascii"))).decode("ascii")
            if self._signing_key is not None else ""
        )
        event = AuthorizationEvent(
            **payload, event_hash=event_hash, signature_b64=signature_b64
        )
        self._events.append(event)
        return event

    def require(self, **request: object) -> AuthorizationEvent:
        event = self.authorize(**request)  # type: ignore[arg-type]
        if not event.authorized:
            raise AuthorizationDenied(event.reason)
        return event


class OverrideAction(str, Enum):
    HOLD = "HOLD"
    REQUIRE_REVIEW = "REQUIRE_REVIEW"
    DISQUALIFY = "DISQUALIFY"
    PERMIT_DISPATCH = "PERMIT_DISPATCH"


@dataclass(frozen=True, slots=True)
class OverrideEvent:
    sequence: int
    task_id: str
    operation: str
    input_hash: str
    manifest_hash: str
    evidence_hash: str
    original_verdict: Verdict
    principal_id: str
    action: OverrideAction
    reason: str
    previous_event_hash: str | None
    authorization_context_hash: str
    authorization_event_hash: str
    event_hash: str


@dataclass(frozen=True, slots=True)
class OverrideOutcome:
    original_verdict: Verdict
    disposition: OverrideAction
    evidence_hash: str


class OverrideController:
    """Append-only in-memory override chain; never edits verification evidence."""

    def __init__(self, authorization: AuthorizationService):
        self._authorization = authorization
        self._events: list[OverrideEvent] = []

    @property
    def events(self) -> tuple[OverrideEvent, ...]:
        return tuple(self._events)

    def apply(
        self,
        *,
        task_id: str,
        operation: str,
        input_hash: str,
        manifest: VersionManifest,
        evidence_hash: str,
        original_verdict: Verdict,
        principal_id: str,
        action: OverrideAction,
        reason: str,
    ) -> OverrideOutcome:
        if not reason.strip() or not evidence_hash.strip():
            raise ValueError("override reason and evidence_hash must not be empty")
        if action is OverrideAction.PERMIT_DISPATCH and original_verdict is not Verdict.PASS:
            raise AuthorizationDenied(
                "dispatch cannot be permitted when the verifier verdict is FAIL or ABSTAIN"
            )
        authorization_context_hash = content_hash({
            "task_id": task_id,
            "operation": operation,
            "task_input_hash": input_hash,
            "manifest_hash": manifest.manifest_hash,
            "evidence_hash": evidence_hash,
            "original_verdict": original_verdict.value,
            "principal_id": principal_id,
            "action": action.value,
            "reason": reason,
        })
        authorization_event = self._authorization.require(
            task_id=task_id,
            operation=operation,
            input_hash=authorization_context_hash,
            manifest=manifest,
            principal_id=principal_id,
            action=action.value,
            scope=f"override:{action.value.lower()}",
        )
        if not self._authorization.verify_event(authorization_event):
            raise AuthorizationDenied("override requires a trusted signed authorization event")
        payload = {
            "sequence": len(self._events),
            "task_id": task_id,
            "operation": operation,
            "input_hash": input_hash,
            "manifest_hash": manifest.manifest_hash,
            "evidence_hash": evidence_hash,
            "original_verdict": original_verdict,
            "principal_id": principal_id,
            "action": action,
            "reason": reason,
            "previous_event_hash": self._events[-1].event_hash if self._events else None,
            "authorization_context_hash": authorization_context_hash,
            "authorization_event_hash": authorization_event.event_hash,
        }
        event = OverrideEvent(**payload, event_hash=content_hash({
            key: value.value if isinstance(value, Enum) else value
            for key, value in payload.items()
        }))
        self._events.append(event)
        return OverrideOutcome(
            original_verdict=original_verdict,
            disposition=action,
            evidence_hash=evidence_hash,
        )

    def verify_chain(self) -> bool:
        previous: str | None = None
        for index, event in enumerate(self._events):
            if event.sequence != index or event.previous_event_hash != previous:
                return False
            payload = {
                "sequence": event.sequence,
                "task_id": event.task_id,
                "operation": event.operation,
                "input_hash": event.input_hash,
                "manifest_hash": event.manifest_hash,
                "evidence_hash": event.evidence_hash,
                "original_verdict": event.original_verdict.value,
                "principal_id": event.principal_id,
                "action": event.action.value,
                "reason": event.reason,
                "previous_event_hash": event.previous_event_hash,
                "authorization_context_hash": event.authorization_context_hash,
                "authorization_event_hash": event.authorization_event_hash,
            }
            if content_hash(payload) != event.event_hash:
                return False
            authorization_event = next(
                (
                    item for item in self._authorization.events
                    if item.event_hash == event.authorization_event_hash
                ),
                None,
            )
            context_hash = content_hash({
                "task_id": event.task_id,
                "operation": event.operation,
                "task_input_hash": event.input_hash,
                "manifest_hash": event.manifest_hash,
                "evidence_hash": event.evidence_hash,
                "original_verdict": event.original_verdict.value,
                "principal_id": event.principal_id,
                "action": event.action.value,
                "reason": event.reason,
            })
            if (
                authorization_event is None
                or not self._authorization.verify_event(authorization_event)
                or not authorization_event.authorized
                or authorization_event.task_id != event.task_id
                or authorization_event.operation != event.operation
                or authorization_event.input_hash != context_hash
                or authorization_event.manifest_hash != event.manifest_hash
                or authorization_event.principal_id != event.principal_id
                or authorization_event.action != event.action.value
                or authorization_event.scope != f"override:{event.action.value.lower()}"
                or event.authorization_context_hash != context_hash
            ):
                return False
            previous = event.event_hash
        return True
