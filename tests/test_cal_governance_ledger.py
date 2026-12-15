from cal import (
    AuthorizationGrant, AuthorizationService, EvidenceLedger, OverrideAction,
    OverrideController, Verdict, VersionManifest,
)


def test_authorization_and_override_events_can_be_persisted(tmp_path):
    manifest = VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")
    authorization = AuthorizationService({
        "engineer-1": AuthorizationGrant(
            principal_id="engineer-1",
            operations=frozenset({"solve"}),
            scopes=frozenset({"execute", "override:hold"}),
        )
    })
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
        ledger.append_authorization_event(auth_event)
        ledger.append_override_event(override.events[0])
        events = ledger.replay(aggregate_id="task-governed")
        assert [event.event_type for event in events] == [
            "cal.authorization", "cal.override",
        ]
        assert events[0].payload["manifest_hash"] == manifest.manifest_hash
        assert events[1].payload["evidence_hash"] == "b" * 64
        assert events[1].payload["original_verdict"] == "FAIL"
        assert ledger.verify().valid
