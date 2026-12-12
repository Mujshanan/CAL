"""Version-bound authorization and human-override controls for CAL-003.

This is an in-memory policy prototype. Principal identities and grants are trusted
configuration supplied by the host; this module does not authenticate people or
provide durable, signed, non-repudiable audit storage.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Mapping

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
    event_hash: str


class AuthorizationDenied(PermissionError):
    """Raised when a requested action lacks an exact scoped authorization."""


class AuthorizationService:
    """Fail-closed authorization against an explicit, host-supplied grant registry."""

    def __init__(self, grants: Mapping[str, AuthorizationGrant]):
        self._grants = dict(grants)
        if any(key != grant.principal_id for key, grant in self._grants.items()):
            raise ValueError("grant registry keys must match principal IDs")
        self._events: list[AuthorizationEvent] = []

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
            }
            if event.sequence != index or event.previous_event_hash != previous:
                raise ValueError("persisted CAL authorization chain is discontinuous")
            if content_hash(payload) != event.event_hash:
                raise ValueError("persisted CAL authorization event hash is invalid")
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
        }
        event = AuthorizationEvent(**payload, event_hash=content_hash(payload))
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
        self._authorization.require(
            task_id=task_id,
            operation=operation,
            input_hash=input_hash,
            manifest=manifest,
            principal_id=principal_id,
            action=action.value,
            scope=f"override:{action.value.lower()}",
        )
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
            }
            if content_hash(payload) != event.event_hash:
                return False
            previous = event.event_hash
        return True
