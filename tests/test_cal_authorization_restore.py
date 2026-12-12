from dataclasses import replace

import pytest

from cal import AuthorizationGrant, AuthorizationService, VersionManifest


def _service():
    return AuthorizationService({
        "host": AuthorizationGrant(
            principal_id="host",
            operations=frozenset({"solve"}),
            scopes=frozenset({"execute"}),
        )
    })


def _events():
    source = _service()
    manifest = VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")
    source.authorize(
        task_id="task-1",
        operation="solve",
        input_hash="input-1",
        manifest=manifest,
        principal_id="host",
        action="admit",
        scope="execute",
    )
    source.authorize(
        task_id="task-2",
        operation="solve",
        input_hash="input-2",
        manifest=manifest,
        principal_id="host",
        action="admit",
        scope="execute",
    )
    return source.events


def test_authorization_history_restores_through_public_validated_api():
    events = _events()
    restored = _service()
    restored.restore_events(events)
    assert restored.events == events


def test_authorization_history_rejects_modified_event():
    events = list(_events())
    events[0] = replace(events[0], reason="modified")
    with pytest.raises(ValueError, match="hash is invalid"):
        _service().restore_events(tuple(events))


def test_authorization_history_rejects_discontinuous_chain():
    events = list(_events())
    events[1] = replace(events[1], previous_event_hash="f" * 64)
    with pytest.raises(ValueError, match="discontinuous"):
        _service().restore_events(tuple(events))


def test_authorization_history_cannot_be_restored_twice_or_over_existing_events():
    events = _events()
    restored = _service()
    restored.restore_events(events)
    with pytest.raises(RuntimeError, match="empty service"):
        restored.restore_events(events)
