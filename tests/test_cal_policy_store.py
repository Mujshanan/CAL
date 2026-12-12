import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from cal import Ed25519Signer
from cal.contracts import canonical_json
from cal.policy_store import (
    PolicyStoreRejected,
    WitnessPolicyStore,
    create_activation_ack,
)
from cal.witness_policy import WitnessPolicy, create_policy_transition


def pins(signers):
    return {
        provider: {signer.key_id: signer.public_key_bytes}
        for provider, signer in signers.items()
    }


def make_policy(signers, *, epoch=0, predecessor=None, threshold=2):
    return WitnessPolicy.create(
        epoch=epoch,
        providers={name: signer.key_id for name, signer in signers.items()},
        threshold=threshold,
        predecessor_digest=predecessor,
    )


def make_transition(old_signers, new_signers, old_policy):
    new_policy = make_policy(
        new_signers, epoch=old_policy.epoch + 1,
        predecessor=old_policy.digest,
    )
    transition = create_policy_transition(
        old_policy, new_policy,
        old_signers=old_signers, new_signers=new_signers,
    )
    return new_policy, transition


def accept_next(store, old_signers, new_signers, old_policy):
    new_policy, transition = make_transition(old_signers, new_signers, old_policy)
    accepted = store.accept_transition(
        transition,
        trusted_old_keys=pins(old_signers),
        trusted_new_keys=pins(new_signers),
    )
    assert accepted.digest == new_policy.digest
    return new_policy


def test_bootstrap_is_explicit_and_durable(tmp_path):
    signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy = make_policy(signers)
    path = tmp_path / "policy.sqlite"
    with WitnessPolicyStore(path) as store:
        with pytest.raises(PolicyStoreRejected, match="explicit bootstrap"):
            store.bootstrap(policy)
        store.bootstrap(policy, bootstrap=True)
        assert store.status()["active_epoch"] == 0
    with WitnessPolicyStore(path) as reopened:
        assert reopened.status()["accepted_digest"] == policy.digest
        assert reopened.status()["active_digest"] == policy.digest


def test_dual_quorum_acceptance_and_monotonic_epoch_reject_stale_replay(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("b", "c", "d")}
    policy0 = make_policy(old)
    path = tmp_path / "policy.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy0, bootstrap=True)
        policy1 = accept_next(store, old, new, policy0)
        with pytest.raises(PolicyStoreRejected, match="incomplete"):
            store.accept_transition(
                create_policy_transition(
                    policy0, policy1,
                    old_signers=old, new_signers=new,
                ),
                trusted_old_keys=pins(old), trusted_new_keys=pins(new),
            )
        assert store.status()["accepted_epoch"] == 1
        assert store.status()["active_epoch"] == 0
        assert store.status()["activation_status"] == "ACCEPTED_PENDING_ACTIVATION"


def test_partial_activation_survives_restart_and_old_policy_stays_active(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = make_policy(old)
    path = tmp_path / "policy.sqlite"
    store = WitnessPolicyStore(path)
    store.bootstrap(policy0, bootstrap=True)
    policy1 = accept_next(store, old, new, policy0)
    activation_id = store.start_activation()
    ack_a = create_activation_ack(activation_id, policy1, "a", new["a"])
    assert store.record_activation_acknowledgement(
        ack_a, trusted_provider_keys=pins(new)
    ) == 1
    with pytest.raises(PolicyStoreRejected, match="quorum not met"):
        store.finalize_activation(activation_id, trusted_provider_keys=pins(new))
    assert store.status()["active_epoch"] == 0
    store.close()

    with WitnessPolicyStore(path) as reopened:
        status = reopened.status()
        assert status["accepted_epoch"] == 1
        assert status["active_epoch"] == 0
        assert status["activation_status"] == "ACTIVATING"
        assert status["activation_acknowledgements"] == 1
        ack_b = create_activation_ack(activation_id, policy1, "b", new["b"])
        assert reopened.record_activation_acknowledgement(
            ack_b, trusted_provider_keys=pins(new)
        ) == 2
        activated = reopened.finalize_activation(
            activation_id, trusted_provider_keys=pins(new)
        )
        assert activated.digest == policy1.digest
        assert reopened.status()["active_epoch"] == 1
        assert reopened.status()["activation_status"] == "ACTIVE"
        assert reopened.get_active_policy().digest == policy1.digest
    with WitnessPolicyStore(path) as after_restart:
        assert after_restart.status()["active_epoch"] == 1
        assert after_restart.status()["accepted_digest"] == policy1.digest


def test_activation_rejects_stale_duplicate_and_untrusted_acknowledgements(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = make_policy(old)
    path = tmp_path / "policy.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy0, bootstrap=True)
        policy1 = accept_next(store, old, new, policy0)
        activation_id = store.start_activation()
        ack = create_activation_ack(activation_id, policy1, "a", new["a"])
        with pytest.raises(PolicyStoreRejected, match="untrusted or revoked"):
            store.record_activation_acknowledgement(
                ack, trusted_provider_keys={"a": {}}
            )
        store.record_activation_acknowledgement(ack, trusted_provider_keys=pins(new))
        with pytest.raises(PolicyStoreRejected, match="duplicate"):
            store.record_activation_acknowledgement(ack, trusted_provider_keys=pins(new))
        stale = create_activation_ack("stale-activation", policy1, "b", new["b"])
        with pytest.raises(PolicyStoreRejected, match="stale attempt"):
            store.record_activation_acknowledgement(
                stale, trusted_provider_keys=pins(new)
            )
        with pytest.raises(PolicyStoreRejected, match="stale, or conflicting"):
            store.finalize_activation("stale-activation", trusted_provider_keys=pins(new))


def test_concurrent_activation_starts_cannot_create_conflicting_pending_attempts(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = make_policy(old)
    path = tmp_path / "policy.sqlite"
    first = WitnessPolicyStore(path)
    second = WitnessPolicyStore(path)
    try:
        first.bootstrap(policy0, bootstrap=True)
        accept_next(first, old, new, policy0)
        def attempt(store):
            try:
                return ("accepted", store.start_activation())
            except PolicyStoreRejected as exc:
                return ("rejected", str(exc))

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(attempt, (first, second)))
        assert sum(outcome[0] == "accepted" for outcome in outcomes) == 1
        assert sum(outcome[0] == "rejected" for outcome in outcomes) == 1
        rejection = next(outcome[1] for outcome in outcomes if outcome[0] == "rejected")
        assert "already pending" in rejection
    finally:
        first.close()
        second.close()


def test_history_export_verify_and_restore_preserve_pending_activation(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = make_policy(old)
    path = tmp_path / "source.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy0, bootstrap=True)
        policy1 = accept_next(store, old, new, policy0)
        activation_id = store.start_activation()
        ack = create_activation_ack(activation_id, policy1, "a", new["a"])
        store.record_activation_acknowledgement(ack, trusted_provider_keys=pins(new))
        exported = store.export_history()

    trusted = {
        policy0.digest: pins(old),
        policy1.digest: pins(new),
    }
    verified = WitnessPolicyStore.verify_history(
        exported, trusted_genesis_policy=policy0,
        trusted_provider_keys_by_digest=trusted,
    )
    assert verified["valid"] is True
    assert verified["accepted_epoch"] == 1
    assert verified["active_epoch"] == 0
    restored_path = tmp_path / "restored.sqlite"
    restored = WitnessPolicyStore.restore_history(
        restored_path, exported, trusted_genesis_policy=policy0,
        trusted_provider_keys_by_digest=trusted,
    )
    assert restored["history_head_hash"] == verified["history_head_hash"]
    assert restored["activation_status"] == "ACTIVATING"
    with pytest.raises(PolicyStoreRejected, match="already exists"):
        WitnessPolicyStore.restore_history(
            restored_path, exported, trusted_genesis_policy=policy0,
            trusted_provider_keys_by_digest=trusted,
        )


def test_history_recovery_checks_key_rotation_and_rejects_tampering(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    rotated = {
        "a": Ed25519Signer.generate(),
        "b": Ed25519Signer.generate(),
        "c": Ed25519Signer.generate(),
    }
    policy0 = make_policy(old)
    policy1 = make_policy(
        rotated, epoch=1, predecessor=policy0.digest,
    )
    transition = create_policy_transition(
        policy0, policy1, old_signers=old, new_signers=rotated,
    )
    path = tmp_path / "source.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy0, bootstrap=True)
        store.accept_transition(
            transition, trusted_old_keys=pins(old), trusted_new_keys=pins(rotated)
        )
        activation_id = store.start_activation()
        ack = create_activation_ack(activation_id, policy1, "a", rotated["a"])
        store.record_activation_acknowledgement(
            ack, trusted_provider_keys=pins(rotated)
        )
        exported = store.export_history()

    trust = {policy0.digest: pins(old), policy1.digest: pins(rotated)}
    assert WitnessPolicyStore.verify_history(
        exported, trusted_genesis_policy=policy0,
        trusted_provider_keys_by_digest=trust,
    )["valid"]
    data = json.loads(exported)
    data["events"][1]["payload"]["policy_digest"] = "0" * 64
    tampered = canonical_json(data)
    with pytest.raises(PolicyStoreRejected, match="hash mismatch"):
        WitnessPolicyStore.verify_history(
            tampered, trusted_genesis_policy=policy0,
            trusted_provider_keys_by_digest=trust,
        )


def test_local_database_event_tampering_is_detected(tmp_path):
    signer = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy = make_policy(signer)
    path = tmp_path / "policy.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy, bootstrap=True)
    connection = sqlite3.connect(path)
    connection.execute("DROP TRIGGER policy_events_no_update")
    connection.execute("UPDATE policy_events SET payload_json = '{}' WHERE sequence = 1")
    connection.commit()
    connection.close()
    with WitnessPolicyStore(path) as reopened:
        with pytest.raises(PolicyStoreRejected, match="hash mismatch"):
            reopened.status()


def test_policy_history_rejects_empty_truncated_and_untrusted_genesis(tmp_path):
    signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy = make_policy(signers)
    with pytest.raises(PolicyStoreRejected, match="empty or incomplete"):
        WitnessPolicyStore.verify_history(
            canonical_json({"schema_version": 1, "events": [], "history_head_hash": "0" * 64}),
            trusted_genesis_policy=policy,
            trusted_provider_keys_by_digest={},
        )
    path = tmp_path / "source.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy, bootstrap=True)
        raw = store.export_history()
    other = make_policy({name: Ed25519Signer.generate() for name in ("a", "b", "c")})
    with pytest.raises(PolicyStoreRejected, match="externally trusted policy"):
        WitnessPolicyStore.verify_history(
            raw, trusted_genesis_policy=other,
            trusted_provider_keys_by_digest={},
        )



def test_epoch_specific_trust_pins_enforce_historical_key_revocation(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = make_policy(old)
    policy1, transition = make_transition(old, new, policy0)
    path = tmp_path / "policy.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy0, bootstrap=True)
        store.accept_transition(
            transition, trusted_old_keys=pins(old), trusted_new_keys=pins(new)
        )
        activation_id = store.start_activation()
        ack = create_activation_ack(activation_id, policy1, "a", new["a"])
        store.record_activation_acknowledgement(
            ack, trusted_provider_keys=pins(new)
        )
        exported = store.export_history()
    trust = {policy0.digest: pins(old), policy1.digest: pins(new)}
    assert WitnessPolicyStore.verify_history(
        exported, trusted_genesis_policy=policy0,
        trusted_provider_keys_by_digest=trust,
    )["valid"]
    revoked_new_epoch = pins(new)
    revoked_new_epoch["a"] = {}
    with pytest.raises(PolicyStoreRejected, match="untrusted or revoked"):
        WitnessPolicyStore.verify_history(
            exported, trusted_genesis_policy=policy0,
            trusted_provider_keys_by_digest={
                policy0.digest: pins(old),
                policy1.digest: revoked_new_epoch,
            },
        )


def test_restore_rejects_tampered_history_before_creating_destination(tmp_path):
    signers = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy = make_policy(signers)
    source = tmp_path / "source.sqlite"
    with WitnessPolicyStore(source) as store:
        store.bootstrap(policy, bootstrap=True)
        exported = store.export_history()
    destination = tmp_path / "recovery.sqlite"
    with pytest.raises(PolicyStoreRejected, match="canonical JSON"):
        WitnessPolicyStore.restore_history(
            destination, exported + b" ",
            trusted_genesis_policy=policy,
            trusted_provider_keys_by_digest={},
        )
    assert not destination.exists()



def test_stale_transition_replay_is_rejected_after_activation(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = make_policy(old)
    policy1, transition = make_transition(old, new, policy0)
    path = tmp_path / "policy.sqlite"
    with WitnessPolicyStore(path) as store:
        store.bootstrap(policy0, bootstrap=True)
        store.accept_transition(
            transition, trusted_old_keys=pins(old), trusted_new_keys=pins(new)
        )
        activation_id = store.start_activation()
        for provider in ("a", "b"):
            ack = create_activation_ack(activation_id, policy1, provider, new[provider])
            store.record_activation_acknowledgement(
                ack, trusted_provider_keys=pins(new)
            )
        store.finalize_activation(
            activation_id, trusted_provider_keys=pins(new)
        )
        with pytest.raises(PolicyStoreRejected, match="policy transition rejected"):
            store.accept_transition(
                transition, trusted_old_keys=pins(old), trusted_new_keys=pins(new)
            )
