from dataclasses import replace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import pytest

from cal import AuthorizationGrant, AuthorizationService, VersionManifest


AUTHORITY_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
AUTHORITY_ID = "restore-test-authority"
AUTHORITY_PUBLIC_KEYS = {
    AUTHORITY_ID: AUTHORITY_KEY.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
}


def _service(*, signing=True):
    kwargs = {
        "authority_id": AUTHORITY_ID,
        "trusted_public_keys": AUTHORITY_PUBLIC_KEYS,
    }
    if signing:
        kwargs["signing_key"] = AUTHORITY_KEY
    return AuthorizationService({
        "host": AuthorizationGrant(
            principal_id="host",
            operations=frozenset({"solve"}),
            scopes=frozenset({"execute"}),
        )
    }, **kwargs)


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
    restored = _service(signing=False)
    restored.restore_events(events)
    assert restored.events == events


def test_authorization_history_rejects_modified_event():
    events = list(_events())
    events[0] = replace(events[0], reason="modified")
    with pytest.raises(ValueError, match="hash is invalid"):
        _service(signing=False).restore_events(tuple(events))


def test_authorization_history_rejects_discontinuous_chain():
    events = list(_events())
    events[1] = replace(events[1], previous_event_hash="f" * 64)
    with pytest.raises(ValueError, match="discontinuous"):
        _service(signing=False).restore_events(tuple(events))


def test_authorization_history_cannot_be_restored_twice_or_over_existing_events():
    events = _events()
    restored = _service(signing=False)
    restored.restore_events(events)
    with pytest.raises(RuntimeError, match="empty service"):
        restored.restore_events(events)
