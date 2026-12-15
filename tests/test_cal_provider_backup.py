from __future__ import annotations

import pytest

from cal import Ed25519Signer, ProviderPolicyCommand, WitnessPolicy, create_policy_transition
from cal.provider_backup import (
    ProviderBackupRejected,
    create_provider_backup,
    restore_provider_backup,
    verify_provider_backup,
)
from cal.provider_service import ProviderPolicyStateStore


def pins(signers):
    return {name: {signer.key_id: signer.public_key_bytes} for name, signer in signers.items()}


def setup_provider(tmp_path):
    old = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    new = {name: Ed25519Signer.generate() for name in ("a", "b", "c")}
    policy0 = WitnessPolicy.create(
        epoch=0, providers={name: signer.key_id for name, signer in old.items()}, threshold=2
    )
    policy1 = WitnessPolicy.create(
        epoch=1, providers={name: signer.key_id for name, signer in new.items()},
        threshold=2, predecessor_digest=policy0.digest,
    )
    transition = create_policy_transition(policy0, policy1, old_signers=old, new_signers=new)
    command = ProviderPolicyCommand(
        activation_id="activation-cal019-001", epoch=1, policy_digest=policy1.digest,
        predecessor_digest=policy0.digest, provider_id="a", key_id=new["a"].key_id,
        policy_payload=policy1.payload(), transition=transition.to_dict(),
    )
    database = tmp_path / "provider-a.sqlite"
    store = ProviderPolicyStateStore(
        database, provider_id="a", signer=new["a"], initial_policy=policy0,
        trusted_old_keys=pins(old), trusted_new_keys=pins(new),
    )
    return store, database, command, old, new, policy1


def test_signed_backup_restores_verified_provider_state(tmp_path):
    store, database, command, old, new, policy1 = setup_provider(tmp_path)
    receipt = store.install(command)
    signer = Ed25519Signer.generate()
    backup = tmp_path / "backup.sqlite"
    manifest_file = tmp_path / "backup.manifest.json"
    manifest = create_provider_backup(
        database, backup, manifest_file, provider_id="a", signer=signer, backup_sequence=1
    )
    verified = verify_provider_backup(
        backup, manifest_file, trusted_backup_keys={signer.key_id: signer.public_key_bytes},
        expected_provider_id="a",
    )
    assert verified == manifest

    restored = tmp_path / "restored.sqlite"
    restore_provider_backup(
        backup, manifest_file, restored,
        trusted_backup_keys={signer.key_id: signer.public_key_bytes},
        expected_manifest_digest=manifest.manifest_digest, minimum_backup_sequence=1,
        expected_provider_id="a",
    )
    reopened = ProviderPolicyStateStore(
        restored, provider_id="a", signer=new["a"], trusted_old_keys=pins(old),
        trusted_new_keys=pins(new),
        trusted_provider_keys_by_digest={
            store.status()["active_policy_digest"]: pins(new),
        },
    )
    assert reopened.status()["active_epoch"] == policy1.epoch
    assert reopened.get_receipt(command.activation_id, command.command_digest) == receipt


def test_stale_backup_is_rejected_against_independent_latest_pin(tmp_path):
    store, database, command, _, _, _ = setup_provider(tmp_path)
    signer = Ed25519Signer.generate()
    trusted = {signer.key_id: signer.public_key_bytes}
    first = create_provider_backup(
        database, tmp_path / "backup-1.sqlite", tmp_path / "backup-1.json",
        provider_id="a", signer=signer, backup_sequence=1,
    )
    store.install(command)
    second = create_provider_backup(
        database, tmp_path / "backup-2.sqlite", tmp_path / "backup-2.json",
        provider_id="a", signer=signer, backup_sequence=2,
        previous_manifest_digest=first.manifest_digest,
    )
    with pytest.raises(ProviderBackupRejected, match="stale backup|externally pinned"):
        restore_provider_backup(
            tmp_path / "backup-1.sqlite", tmp_path / "backup-1.json",
            tmp_path / "stale.sqlite", trusted_backup_keys=trusted,
            expected_manifest_digest=second.manifest_digest, minimum_backup_sequence=2,
            expected_provider_id="a",
        )
    restored = restore_provider_backup(
        tmp_path / "backup-2.sqlite", tmp_path / "backup-2.json",
        tmp_path / "latest.sqlite", trusted_backup_keys=trusted,
        expected_manifest_digest=second.manifest_digest, minimum_backup_sequence=2,
        expected_provider_id="a",
    )
    assert restored.manifest_digest == second.manifest_digest


def test_backup_database_tampering_is_detected(tmp_path):
    _, database, _, _, _, _ = setup_provider(tmp_path)
    signer = Ed25519Signer.generate()
    backup = tmp_path / "backup.sqlite"
    manifest = tmp_path / "backup.json"
    create_provider_backup(
        database, backup, manifest, provider_id="a", signer=signer, backup_sequence=1
    )
    with backup.open("ab") as stream:
        stream.write(b"tampered")
    with pytest.raises(ProviderBackupRejected, match="SHA-256"):
        verify_provider_backup(backup, manifest, trusted_backup_keys={signer.key_id: signer.public_key_bytes})


def test_manifest_signature_tampering_is_detected(tmp_path):
    _, database, _, _, _, _ = setup_provider(tmp_path)
    signer = Ed25519Signer.generate()
    backup = tmp_path / "backup.sqlite"
    manifest = tmp_path / "backup.json"
    create_provider_backup(
        database, backup, manifest, provider_id="a", signer=signer, backup_sequence=1
    )
    text = manifest.read_text()
    manifest.write_text(text.replace('"backup_sequence":1', '"backup_sequence":2'))
    with pytest.raises(ProviderBackupRejected):
        verify_provider_backup(backup, manifest, trusted_backup_keys={signer.key_id: signer.public_key_bytes})


def test_restore_refuses_missing_external_pin_and_existing_destination(tmp_path):
    _, database, _, _, _, _ = setup_provider(tmp_path)
    signer = Ed25519Signer.generate()
    backup = tmp_path / "backup.sqlite"
    manifest_file = tmp_path / "backup.json"
    manifest = create_provider_backup(
        database, backup, manifest_file, provider_id="a", signer=signer, backup_sequence=1
    )
    with pytest.raises(ValueError, match="externally retained"):
        restore_provider_backup(
            backup, manifest_file, tmp_path / "missing-pin.sqlite",
            trusted_backup_keys={signer.key_id: signer.public_key_bytes},
            expected_manifest_digest="", minimum_backup_sequence=1,
        )
    destination = tmp_path / "already-there.sqlite"
    destination.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        restore_provider_backup(
            backup, manifest_file, destination,
            trusted_backup_keys={signer.key_id: signer.public_key_bytes},
            expected_manifest_digest=manifest.manifest_digest, minimum_backup_sequence=1,
        )
    assert destination.read_bytes() == b"keep"


def test_non_genesis_backup_requires_previous_manifest_digest(tmp_path):
    _, database, _, _, _, _ = setup_provider(tmp_path)
    with pytest.raises(ValueError, match="previous_manifest_digest"):
        create_provider_backup(
            database, tmp_path / "backup.sqlite", tmp_path / "backup.json",
            provider_id="a", signer=Ed25519Signer.generate(), backup_sequence=2,
        )


def test_backup_rejects_colliding_output_paths_and_non_integer_sequence(tmp_path):
    _, database, _, _, _, _ = setup_provider(tmp_path)
    signer = Ed25519Signer.generate()
    same_path = tmp_path / "same-output"
    with pytest.raises(ValueError, match="different paths"):
        create_provider_backup(
            database, same_path, same_path, provider_id="a", signer=signer, backup_sequence=1
        )
    with pytest.raises(ValueError, match="positive integer"):
        create_provider_backup(
            database, tmp_path / "backup.sqlite", tmp_path / "backup.json",
            provider_id="a", signer=signer, backup_sequence=True,
        )
