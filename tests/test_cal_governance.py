import pytest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cal import (
    AuthorizationDenied,
    AuthorizationGrant,
    AuthorizationService,
    OverrideAction,
    OverrideController,
    Verdict,
    VersionManifest,
)


@pytest.fixture
def context():
    manifest = VersionManifest("1", "task-7", "model-A", "solver-2.1", "policy-3", "verify-4")
    grant = AuthorizationGrant(
        principal_id="engineer-17",
        operations=frozenset({"solve"}),
        scopes=frozenset({
            "dispatch",
            "override:hold",
            "override:require_review",
            "override:disqualify",
            "override:permit_dispatch",
        }),
    )
    authority_key = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    authority_id = "governance-test-authority"
    trusted_public_keys = {
        authority_id: authority_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    }
    auth = AuthorizationService(
        {"engineer-17": grant}, authority_id=authority_id, signing_key=authority_key,
        trusted_public_keys=trusted_public_keys,
    )
    return manifest, auth


def test_authorization_binds_task_input_and_version_manifest(context):
    manifest, auth = context
    event = auth.authorize(
        task_id="task-7", operation="solve", input_hash="input-sha",
        manifest=manifest, principal_id="engineer-17", action="dispatch", scope="dispatch",
    )
    assert event.authorized
    assert event.manifest_hash == manifest.manifest_hash
    assert event.input_hash == "input-sha"


def test_unknown_principal_fails_closed(context):
    manifest, auth = context
    with pytest.raises(AuthorizationDenied):
        auth.require(
            task_id="task-7", operation="solve", input_hash="input-sha",
            manifest=manifest, principal_id="unknown", action="dispatch", scope="dispatch",
        )


def test_scope_and_operation_mismatch_fail_closed(context):
    manifest, auth = context
    for operation, scope in (("delete", "dispatch"), ("solve", "admin")):
        with pytest.raises(AuthorizationDenied):
            auth.require(
                task_id="task-7", operation=operation, input_hash="input-sha",
                manifest=manifest, principal_id="engineer-17", action="dispatch", scope=scope,
            )


def test_authorization_event_hash_changes_with_exact_input_or_version(context):
    manifest, auth = context
    first = auth.authorize(
        task_id="task-7", operation="solve", input_hash="input-a",
        manifest=manifest, principal_id="engineer-17", action="dispatch", scope="dispatch",
    )
    second = auth.authorize(
        task_id="task-7", operation="solve", input_hash="input-b",
        manifest=manifest, principal_id="engineer-17", action="dispatch", scope="dispatch",
    )
    assert first.event_hash != second.event_hash


def test_override_preserves_fail_verdict_and_evidence_hash(context):
    manifest, auth = context
    controller = OverrideController(auth)
    outcome = controller.apply(
        task_id="task-7", operation="solve", input_hash="input-sha",
        manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.FAIL,
        principal_id="engineer-17", action=OverrideAction.REQUIRE_REVIEW,
        reason="Independent human review requested.",
    )
    assert outcome.original_verdict is Verdict.FAIL
    assert outcome.disposition is OverrideAction.REQUIRE_REVIEW
    assert outcome.evidence_hash == "evidence-sha"
    assert controller.events[0].original_verdict is Verdict.FAIL


def test_abstain_cannot_be_overridden_into_dispatch(context):
    manifest, auth = context
    controller = OverrideController(auth)
    with pytest.raises(AuthorizationDenied):
        controller.apply(
            task_id="task-7", operation="solve", input_hash="input-sha",
            manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.ABSTAIN,
            principal_id="engineer-17", action=OverrideAction.PERMIT_DISPATCH,
            reason="Attempted bypass.",
        )
    assert controller.events == ()


def test_fail_cannot_be_overridden_into_dispatch(context):
    manifest, auth = context
    controller = OverrideController(auth)
    with pytest.raises(AuthorizationDenied):
        controller.apply(
            task_id="task-7", operation="solve", input_hash="input-sha",
            manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.FAIL,
            principal_id="engineer-17", action=OverrideAction.PERMIT_DISPATCH,
            reason="Attempted bypass.",
        )


def test_override_requires_explicit_action_scope(context):
    manifest, _ = context
    limited_grant = AuthorizationGrant(
        principal_id="engineer-17",
        operations=frozenset({"solve"}),
        scopes=frozenset({"dispatch"}),
    )
    auth = AuthorizationService({"engineer-17": limited_grant})
    controller = OverrideController(auth)
    with pytest.raises(AuthorizationDenied):
        controller.apply(
            task_id="task-7", operation="solve", input_hash="input-sha",
            manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.PASS,
            principal_id="engineer-17", action=OverrideAction.HOLD,
            reason="Hold pending clarification.",
        )


def test_override_event_chain_is_hash_bound_and_verifiable(context):
    manifest, auth = context
    controller = OverrideController(auth)
    for action in (OverrideAction.HOLD, OverrideAction.REQUIRE_REVIEW):
        controller.apply(
            task_id="task-7", operation="solve", input_hash="input-sha",
            manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.ABSTAIN,
            principal_id="engineer-17", action=action, reason="Human governance action.",
        )
    assert controller.verify_chain()
    assert controller.events[1].previous_event_hash == controller.events[0].event_hash


def test_override_event_tampering_is_detected(context):
    from dataclasses import replace

    manifest, auth = context
    controller = OverrideController(auth)
    controller.apply(
        task_id="task-7", operation="solve", input_hash="input-sha",
        manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.FAIL,
        principal_id="engineer-17", action=OverrideAction.HOLD, reason="Hold.",
    )
    controller._events[0] = replace(controller.events[0], reason="tampered")
    assert not controller.verify_chain()


def test_version_manifest_rejects_missing_versions():
    with pytest.raises(ValueError):
        VersionManifest("1", "", "m", "s", "p", "v")

def test_grants_property_returns_defensive_snapshot_for_process_adapters(context):
    _, auth = context
    grants = auth.grants
    assert set(grants) == {"engineer-17"}
    assert grants["engineer-17"] is auth.grants["engineer-17"]
    grants.clear()
    assert "engineer-17" in auth.grants




def test_restore_events_rejects_tampered_authority_signature():
    from dataclasses import replace
    import base64
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    grant = AuthorizationGrant(
        "engineer-17", frozenset({"solve"}), frozenset({"dispatch"})
    )
    signer = AuthorizationService(
        {"engineer-17": grant}, authority_id="governance-test",
        signing_key=key, trusted_public_keys={"governance-test": public},
    )
    event = signer.authorize(
        task_id="task-7", operation="solve", input_hash="input-sha",
        manifest=VersionManifest("1", "task-7", "model-A", "solver-2.1", "policy-3", "verify-4"),
        principal_id="engineer-17", action="dispatch", scope="dispatch",
    )
    restored = AuthorizationService(
        {"engineer-17": grant}, trusted_public_keys={"governance-test": public}
    )
    tampered = replace(event, signature_b64=base64.b64encode(bytes(64)).decode("ascii"))
    with pytest.raises(ValueError, match="signature is invalid"):
        restored.restore_events((tampered,))



def test_override_rejects_unsigned_authorization_even_when_grant_allows_action(context):
    manifest, signed_auth = context
    unsigned_auth = AuthorizationService(signed_auth.grants)
    controller = OverrideController(unsigned_auth)
    with pytest.raises(AuthorizationDenied, match="trusted signed authorization"):
        controller.apply(
            task_id="task-7", operation="solve", input_hash="input-sha",
            manifest=manifest, evidence_hash="evidence-sha", original_verdict=Verdict.FAIL,
            principal_id="engineer-17", action=OverrideAction.HOLD,
            reason="Unsigned override must be rejected.",
        )
    assert controller.events == ()
