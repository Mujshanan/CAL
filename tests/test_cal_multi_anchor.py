import json

import pytest

from cal import (
    AnchorHTTPClient,
    AnchorRejected,
    AnchorStore,
    AnchorReceipt,
    Ed25519Signer,
    EvidenceExport,
    EvidenceLedger,
    LedgerCheckpoint,
    RollbackDetected,
    WitnessBundle,
)
from cal.anchor_service import AnchorUnavailable
from cal.multi_anchor import (
    MultiAnchorHTTPClient,
    restore_multi_provider_evidence_export,
    verify_multi_provider_recovery_export,
)


def trusted(signer):
    return {signer.key_id: signer.public_key_bytes}


class StoreClient:
    def __init__(self, provider_id, signer, store):
        self.provider_id = provider_id
        self.pinned_provider_public_key = signer.public_key_bytes
        self.pinned_provider_key_id = signer.key_id
        self.store = store
        self.unavailable = False

    def publish_export(self, raw_export):
        if self.unavailable:
            raise AnchorUnavailable("simulated provider outage")
        return self.store.publish_export(raw_export, trusted_signing_keys=LEDGER_TRUST)

    def latest(self):
        if self.unavailable:
            raise AnchorUnavailable("simulated provider outage")
        return self.store.latest()


def make_export(path, signer, count=2):
    with EvidenceLedger(path) as ledger:
        for index in range(count):
            ledger.append(
                event_type="test.event",
                aggregate_id="cal-014",
                payload={"index": index},
            )
        checkpoint = LedgerCheckpoint.create(
            ledger, signer, issued_at="2026-12-08T18:00:00Z"
        )
        return EvidenceExport.create(ledger, checkpoint), checkpoint


def make_clients(tmp_path, ledger_signer):
    global LEDGER_TRUST
    LEDGER_TRUST = trusted(ledger_signer)
    clients = {}
    stores = []
    signers = {}
    for provider_id in ("provider-a", "provider-b", "provider-c"):
        signer = Ed25519Signer.generate()
        store = AnchorStore(
            tmp_path / f"{provider_id}.sqlite",
            provider_id=provider_id,
            signer=signer,
        )
        clients[provider_id] = StoreClient(provider_id, signer, store)
        stores.append(store)
        signers[provider_id] = signer
    return clients, stores, signers


def close_stores(stores):
    for store in stores:
        store.close()


def test_two_of_three_publish_and_latest_bundle_is_verified(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        export, checkpoint = make_export(tmp_path / "ledger.sqlite", ledger_signer)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        bundle = quorum.publish_export(export)
        assert isinstance(bundle, WitnessBundle)
        assert len(bundle.receipts) == 3
        latest = quorum.latest()
        assert latest["checkpoint"]["checkpoint_hash"] == checkpoint.checkpoint_hash
        assert latest["provider_ids"] == ("provider-a", "provider-b", "provider-c")
        assert latest["required_witnesses"] == 2
    finally:
        close_stores(stores)


def test_provider_outage_is_tolerated_only_when_quorum_remains(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        export, _ = make_export(tmp_path / "ledger.sqlite", ledger_signer)
        clients["provider-c"].unavailable = True
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        bundle = quorum.publish_export(export)
        assert len(bundle.receipts) == 2
        assert set(quorum.latest()["provider_ids"]) == {"provider-a", "provider-b"}
    finally:
        close_stores(stores)


def test_publication_and_recovery_fail_when_threshold_is_not_met(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        export, _ = make_export(tmp_path / "ledger.sqlite", ledger_signer)
        clients["provider-b"].unavailable = True
        clients["provider-c"].unavailable = True
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        with pytest.raises(AnchorUnavailable, match="publication quorum unavailable"):
            quorum.publish_export(export)
        with pytest.raises(AnchorUnavailable, match="latest-state quorum unavailable"):
            quorum.latest()
    finally:
        close_stores(stores)


def test_newer_minority_head_prevents_fallback_to_lower_quorum(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        old_export, _ = make_export(tmp_path / "old.sqlite", ledger_signer, count=1)
        new_export, _ = make_export(tmp_path / "new.sqlite", ledger_signer, count=2)
        # Create a genuine extension rather than an unrelated sequence-2 history.
        with EvidenceLedger(tmp_path / "source.sqlite") as ledger:
            ledger.append(event_type="test.event", aggregate_id="cal-014", payload={"index": 0})
            old_checkpoint = LedgerCheckpoint.create(ledger, ledger_signer)
            old_export = EvidenceExport.create(ledger, old_checkpoint)
            ledger.append(event_type="test.event", aggregate_id="cal-014", payload={"index": 1})
            new_checkpoint = LedgerCheckpoint.create(ledger, ledger_signer)
            new_export = EvidenceExport.create(ledger, new_checkpoint)
        clients["provider-a"].publish_export(old_export)
        clients["provider-b"].publish_export(old_export)
        clients["provider-c"].publish_export(new_export)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        with pytest.raises(RollbackDetected, match="newest observed"):
            quorum.latest()
    finally:
        close_stores(stores)


def test_same_sequence_provider_fork_is_rejected(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        with EvidenceLedger(tmp_path / "source-a.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            export_a, _ = make_export_from_ledger(ledger, ledger_signer)
        with EvidenceLedger(tmp_path / "source-b.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 2})
            export_b, _ = make_export_from_ledger(ledger, ledger_signer)
        clients["provider-a"].publish_export(export_a)
        clients["provider-b"].publish_export(export_a)
        clients["provider-c"].publish_export(export_b)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        with pytest.raises(RollbackDetected, match="conflicting checkpoints"):
            quorum.latest()
    finally:
        close_stores(stores)


def make_export_from_ledger(ledger, signer):
    checkpoint = LedgerCheckpoint.create(ledger, signer)
    return EvidenceExport.create(ledger, checkpoint), checkpoint


def test_restart_provider_stores_then_restore_without_original_ledger_host(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, provider_signers = make_clients(tmp_path, ledger_signer)
    export, checkpoint = make_export(tmp_path / "original-ledger.sqlite", ledger_signer, count=3)
    quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
    bundle = quorum.publish_export(export)
    assert len(bundle.receipts) == 3
    close_stores(stores)

    # Re-open the separately retained provider databases after the ledger host is gone.
    reopened = {}
    reopened_stores = []
    for provider_id, signer in provider_signers.items():
        store = AnchorStore(
            tmp_path / f"{provider_id}.sqlite",
            provider_id=provider_id,
            signer=signer,
        )
        reopened_stores.append(store)
        reopened[provider_id] = StoreClient(provider_id, signer, store)
    try:
        recovery = MultiAnchorHTTPClient(reopened, required_witnesses=2)
        accepted = verify_multi_provider_recovery_export(
            export,
            recovery,
            trusted_signing_keys=trusted(ledger_signer),
            bootstrap=True,
        )
        assert accepted["checkpoint"]["checkpoint_hash"] == checkpoint.checkpoint_hash
        assert accepted["provider_ids"] == ("provider-a", "provider-b", "provider-c")

        destination = tmp_path / "restored.sqlite"
        result = restore_multi_provider_evidence_export(
            export,
            destination,
            recovery,
            trusted_signing_keys=trusted(ledger_signer),
            bootstrap=True,
        )
        assert result.event_count == 3
        assert result.checkpoint_hash == checkpoint.checkpoint_hash
        assert result.required_witnesses == 2
        assert WitnessBundle.from_bytes(result.witness_bundle).receipts
        with EvidenceLedger(destination) as restored:
            assert restored.verify().valid
            assert restored.verify().last_hash == checkpoint.head_hash
        with pytest.raises(FileExistsError):
            restore_multi_provider_evidence_export(
                export,
                destination,
                recovery,
                trusted_signing_keys=trusted(ledger_signer),
                bootstrap=True,
            )
    finally:
        close_stores(reopened_stores)


def test_recovery_rejects_stale_export_and_tampered_export(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        with EvidenceLedger(tmp_path / "source.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            old_export, _ = make_export_from_ledger(ledger, ledger_signer)
            ledger.append(event_type="two", aggregate_id="x", payload={"v": 2})
            latest_export, checkpoint = make_export_from_ledger(ledger, ledger_signer)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        quorum.publish_export(latest_export)
        with pytest.raises(RollbackDetected, match="not the latest"):
            verify_multi_provider_recovery_export(
                old_export, quorum, trusted_signing_keys=trusted(ledger_signer)
            )
        tampered = json.loads(latest_export)
        tampered["events"][0]["payload"]["v"] = 999
        from cal.contracts import canonical_json
        with pytest.raises(AnchorRejected, match="offline CAL verification"):
            verify_multi_provider_recovery_export(
                canonical_json(tampered).encode(),
                quorum,
                trusted_signing_keys=trusted(ledger_signer),
            )
    finally:
        close_stores(stores)


def test_optional_previous_checkpoint_progression_is_enforced(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        with EvidenceLedger(tmp_path / "source.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            previous = LedgerCheckpoint.create(ledger, ledger_signer)
            ledger.append(event_type="two", aggregate_id="x", payload={"v": 2})
            export, _ = make_export_from_ledger(ledger, ledger_signer)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        quorum.publish_export(export)
        accepted = verify_multi_provider_recovery_export(
            export,
            quorum,
            trusted_signing_keys=trusted(ledger_signer),
            previous_checkpoint=previous.to_dict(),
        )
        assert accepted["progression"].status == "ADVANCED"
        wrong_previous = dict(previous.to_dict())
        wrong_previous["head_sequence"] = 2
        wrong_previous["event_count"] = 2
        with pytest.raises(RollbackDetected, match="progression"):
            verify_multi_provider_recovery_export(
                export,
                quorum,
                trusted_signing_keys=trusted(ledger_signer),
                previous_checkpoint=wrong_previous,
            )
    finally:
        close_stores(stores)


def test_multi_provider_client_rejects_duplicate_signing_key_and_invalid_threshold(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        clients["provider-b"].pinned_provider_key_id = clients["provider-a"].pinned_provider_key_id
        with pytest.raises(ValueError, match="one provider signing key"):
            MultiAnchorHTTPClient(clients, required_witnesses=2)
        with pytest.raises(ValueError, match="required_witnesses"):
            MultiAnchorHTTPClient(
                {"provider-a": clients["provider-a"]}, required_witnesses=2
            )
    finally:
        close_stores(stores)


def test_previous_checkpoint_must_be_a_trusted_signed_prefix(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    attacker_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        with EvidenceLedger(tmp_path / "source.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            previous = LedgerCheckpoint.create(ledger, ledger_signer)
            attacker_previous = LedgerCheckpoint.create(ledger, attacker_signer)
            ledger.append(event_type="two", aggregate_id="x", payload={"v": 2})
            export, _ = make_export_from_ledger(ledger, ledger_signer)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        quorum.publish_export(export)

        tampered = previous.to_dict()
        tampered["checkpoint_hash"] = "f" * 64
        with pytest.raises(RollbackDetected, match="not a trusted signed prefix"):
            verify_multi_provider_recovery_export(
                export, quorum, trusted_signing_keys=trusted(ledger_signer),
                previous_checkpoint=tampered,
            )

        with pytest.raises(RollbackDetected, match="not a trusted signed prefix"):
            verify_multi_provider_recovery_export(
                export, quorum, trusted_signing_keys=trusted(ledger_signer),
                previous_checkpoint=attacker_previous.to_dict(),
            )
    finally:
        close_stores(stores)



def test_quorum_threshold_must_be_strict_majority(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        with pytest.raises(ValueError, match="strict majority"):
            MultiAnchorHTTPClient(clients, required_witnesses=1)
        assert MultiAnchorHTTPClient(clients, required_witnesses=2).required_witnesses == 2
        assert MultiAnchorHTTPClient(clients, required_witnesses=3).required_witnesses == 3
    finally:
        close_stores(stores)


def test_provider_key_rotation_accepts_old_retained_receipt_during_overlap(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    old_provider_signer = Ed25519Signer.generate()
    new_provider_signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "rotation-ledger.sqlite") as ledger:
        ledger.append(event_type="rotation.test", aggregate_id="cal-014", payload={"v": 1})
        checkpoint = LedgerCheckpoint.create(ledger, ledger_signer)
    old_receipt = AnchorReceipt.create(
        checkpoint, "provider-a", old_provider_signer,
        anchored_at="2026-12-08T18:00:00Z",
    )

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def read(self, size=-1):
            payload = json.dumps({
                "checkpoint": checkpoint.to_dict(),
                "receipt": old_receipt.to_dict(),
            }).encode("utf-8")
            return payload if size < 0 else payload[:size]

    client = AnchorHTTPClient(
        "https://provider-a.example",
        provider_id="provider-a",
        pinned_provider_public_key=new_provider_signer.public_key_bytes,
        additional_pinned_provider_public_keys={
            old_provider_signer.key_id: old_provider_signer.public_key_bytes,
        },
        bearer_token="test-token",
        opener=lambda *_args, **_kwargs: Response(),
    )
    retained = client.latest()
    assert retained["receipt"]["key_id"] == old_provider_signer.key_id

    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        clients["provider-a"] = client
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        assert set(quorum.trusted_provider_keys["provider-a"]) == {
            old_provider_signer.key_id, new_provider_signer.key_id,
        }
    finally:
        close_stores(stores)


def test_provider_key_rotation_fails_closed_without_old_key_overlap(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    old_provider_signer = Ed25519Signer.generate()
    new_provider_signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "rotation-ledger.sqlite") as ledger:
        ledger.append(event_type="rotation.test", aggregate_id="cal-014", payload={"v": 1})
        checkpoint = LedgerCheckpoint.create(ledger, ledger_signer)
    old_receipt = AnchorReceipt.create(
        checkpoint, "provider-a", old_provider_signer,
        anchored_at="2026-12-08T18:00:00Z",
    )

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def read(self, size=-1):
            payload = json.dumps({
                "checkpoint": checkpoint.to_dict(),
                "receipt": old_receipt.to_dict(),
            }).encode("utf-8")
            return payload if size < 0 else payload[:size]

    client = AnchorHTTPClient(
        "https://provider-a.example",
        provider_id="provider-a",
        pinned_provider_public_key=new_provider_signer.public_key_bytes,
        bearer_token="test-token",
        opener=lambda *_args, **_kwargs: Response(),
    )
    with pytest.raises(AnchorRejected, match="latest anchor receipt failed verification"):
        client.latest()


def test_strict_recovery_requires_prior_checkpoint_and_bootstrap_is_explicit(tmp_path):
    ledger_signer = Ed25519Signer.generate()
    clients, stores, _ = make_clients(tmp_path, ledger_signer)
    try:
        export, _ = make_export(tmp_path / "source.sqlite", ledger_signer)
        quorum = MultiAnchorHTTPClient(clients, required_witnesses=2)
        quorum.publish_export(export)
        with pytest.raises(RollbackDetected, match="requires a previously trusted checkpoint"):
            verify_multi_provider_recovery_export(
                export, quorum, trusted_signing_keys=trusted(ledger_signer)
            )
        accepted = verify_multi_provider_recovery_export(
            export, quorum, trusted_signing_keys=trusted(ledger_signer), bootstrap=True
        )
        assert accepted["progression"]["status"] == "BOOTSTRAP"
        assert accepted["progression"]["extension_verified"] is False
        with pytest.raises(RollbackDetected, match="mutually exclusive"):
            verify_multi_provider_recovery_export(
                export, quorum, trusted_signing_keys=trusted(ledger_signer),
                previous_checkpoint={}, bootstrap=True,
            )
    finally:
        close_stores(stores)
