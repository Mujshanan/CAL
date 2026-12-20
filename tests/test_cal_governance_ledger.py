from dataclasses import replace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cal import (
    AuthorizationGrant, AuthorizationService, EvidenceLedger, OverrideAction,
    OverrideController, Verdict, VersionManifest, content_hash,
)


def test_authorization_and_override_events_can_be_persisted(tmp_path):
    manifest = VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")
    authority_key = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    authority_id = "governance-ledger-test"
    trusted_public_keys = {
        authority_id: authority_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    }
    authorization = AuthorizationService({
        "engineer-1": AuthorizationGrant(
            principal_id="engineer-1",
            operations=frozenset({"solve"}),
            scopes=frozenset({"execute", "override:hold"}),
        )
    }, authority_id=authority_id, signing_key=authority_key,
       trusted_public_keys=trusted_public_keys)
    auth_event = authorization.authorize(
        task_id="task-governed", operation="solve", input_hash="a" * 64,
        manifest=manifest, principal_id="engineer-1", action="execute", scope="execute",
    )
    override = OverrideController(authorization)
    override.apply(
        task_id="task-governed", operation="solve", input_hash="a" * 64,
        manifest=manifest, evidence_hash="b" * 64, original_verdict=Verdict.FAIL,
        principal_id="engineer-1", action=OverrideAction.HOLD, reason="Hold for review",
    )
    with EvidenceLedger(tmp_path / "governance.sqlite") as ledger:
        ledger.append_authorization_event(
            auth_event, trusted_authority_public_keys=trusted_public_keys
        )
        ledger.append_authorization_event(
            authorization.events[-1], trusted_authority_public_keys=trusted_public_keys
        )
        ledger.append_override_event(
            override.events[0], trusted_authority_public_keys=trusted_public_keys
        )
        events = ledger.replay(aggregate_id="task-governed")
        assert [event.event_type for event in events] == [
            "cal.authorization", "cal.authorization", "cal.override",
        ]
        assert events[0].payload["manifest_hash"] == manifest.manifest_hash
        assert events[2].payload["evidence_hash"] == "b" * 64
        assert events[2].payload["original_verdict"] == "FAIL"
        assert events[2].payload["authorization_event_hash"] == authorization.events[-1].event_hash
        assert ledger.verify().valid



def test_generic_ledger_append_cannot_forge_authorization_event(tmp_path):
    import pytest

    with EvidenceLedger(tmp_path / "generic-auth.sqlite") as ledger:
        with pytest.raises(PermissionError, match="require signed append_authorization_event"):
            ledger.append(
                event_type="cal.authorization",
                aggregate_id="task-forged",
                payload={"authorized": True, "event_hash": "f" * 64},
            )
        assert ledger.replay() == ()



def test_generic_ledger_append_cannot_forge_override_event(tmp_path):
    import pytest

    with EvidenceLedger(tmp_path / "generic-override.sqlite") as ledger:
        with pytest.raises(PermissionError, match="require signed append_override_event"):
            ledger.append(
                event_type="cal.override",
                aggregate_id="task-forged",
                payload={"action": "HOLD", "event_hash": "f" * 64},
            )
        assert ledger.replay() == ()


def test_override_append_requires_matching_signed_authorization(tmp_path):
    import pytest

    authority_key = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    authority_id = "governance-ledger-test"
    trusted_public_keys = {
        authority_id: authority_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    }
    authorization = AuthorizationService({
        "engineer-1": AuthorizationGrant(
            principal_id="engineer-1", operations=frozenset({"solve"}),
            scopes=frozenset({"override:hold"}),
        )
    }, authority_id=authority_id, signing_key=authority_key,
       trusted_public_keys=trusted_public_keys)
    manifest = VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")
    controller = OverrideController(authorization)
    controller.apply(
        task_id="task-governed", operation="solve", input_hash="a" * 64,
        manifest=manifest, evidence_hash="b" * 64, original_verdict=Verdict.FAIL,
        principal_id="engineer-1", action=OverrideAction.HOLD, reason="Hold for review",
    )
    with EvidenceLedger(tmp_path / "missing-auth.sqlite") as ledger:
        with pytest.raises(PermissionError, match="not bound to a matching signed authorization"):
            ledger.append_override_event(
                controller.events[0], trusted_authority_public_keys=trusted_public_keys
            )
        assert ledger.replay() == ()



def test_override_payload_cannot_be_changed_under_existing_authorization(tmp_path):
    import pytest

    authority_key = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    authority_id = "governance-ledger-test"
    trusted_public_keys = {
        authority_id: authority_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    }
    authorization = AuthorizationService({
        "engineer-1": AuthorizationGrant(
            principal_id="engineer-1", operations=frozenset({"solve"}),
            scopes=frozenset({"override:hold"}),
        )
    }, authority_id=authority_id, signing_key=authority_key,
       trusted_public_keys=trusted_public_keys)
    manifest = VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")
    controller = OverrideController(authorization)
    controller.apply(
        task_id="task-governed", operation="solve", input_hash="a" * 64,
        manifest=manifest, evidence_hash="b" * 64, original_verdict=Verdict.FAIL,
        principal_id="engineer-1", action=OverrideAction.HOLD, reason="Hold for review",
    )
    event = controller.events[0]
    tampered_payload = {
        "sequence": event.sequence, "task_id": event.task_id,
        "operation": event.operation, "input_hash": event.input_hash,
        "manifest_hash": event.manifest_hash, "evidence_hash": "c" * 64,
        "original_verdict": event.original_verdict.value, "principal_id": event.principal_id,
        "action": event.action.value, "reason": event.reason,
        "previous_event_hash": event.previous_event_hash,
        "authorization_context_hash": event.authorization_context_hash,
        "authorization_event_hash": event.authorization_event_hash,
    }
    forged = replace(event, evidence_hash="c" * 64, event_hash=content_hash(tampered_payload))
    with EvidenceLedger(tmp_path / "tampered-override.sqlite") as ledger:
        ledger.append_authorization_event(
            authorization.events[0], trusted_authority_public_keys=trusted_public_keys
        )
        with pytest.raises(PermissionError, match="not bound to a matching signed authorization"):
            ledger.append_override_event(
                forged, trusted_authority_public_keys=trusted_public_keys
            )
        assert [item.event_type for item in ledger.replay()] == ["cal.authorization"]
