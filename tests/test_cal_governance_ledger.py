from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cal import (
    AuthorizationGrant, AuthorizationService, EvidenceLedger, OverrideAction,
    OverrideController, Verdict, VersionManifest,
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
        ledger.append_override_event(override.events[0])
        events = ledger.replay(aggregate_id="task-governed")
        assert [event.event_type for event in events] == [
            "cal.authorization", "cal.override",
        ]
        assert events[0].payload["manifest_hash"] == manifest.manifest_hash
        assert events[1].payload["evidence_hash"] == "b" * 64
        assert events[1].payload["original_verdict"] == "FAIL"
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
