import base64
import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from cal import (
    AnchorHTTPClient, AnchorRejected, AnchorStore, restore_evidence_export,
    Ed25519Signer, EvidenceExport, EvidenceLedger, LedgerCheckpoint,
    RollbackDetected, serve_anchor_store, verify_recovery_export,
)
from cal.anchor_service import make_anchor_handler
from cal.contracts import canonical_json


def trusted(signer):
    return {signer.key_id: signer.public_key_bytes}


def make_export(ledger, signer):
    checkpoint = LedgerCheckpoint.create(ledger, signer)
    return EvidenceExport.create(ledger, checkpoint), checkpoint


def test_anchor_store_persists_receipts_and_publication_is_idempotent(tmp_path):
    ledger_signer, provider_signer = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider_signer)
    try:
        with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            export, checkpoint = make_export(ledger, ledger_signer)
            first = store.publish_export(export, trusted_signing_keys=trusted(ledger_signer))
            repeated = store.publish_export(export, trusted_signing_keys=trusted(ledger_signer))
        assert first == repeated
        latest = store.latest()
        assert latest["checkpoint"]["checkpoint_hash"] == checkpoint.checkpoint_hash
        assert latest["receipt"] == first.to_dict()
        assert store.get(checkpoint.checkpoint_hash)["receipt"] == first.to_dict()
    finally:
        store.close()


def test_anchor_store_rejects_rollback_and_same_sequence_fork(tmp_path):
    ledger_signer, provider_signer = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider_signer)
    try:
        with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            old_export, _ = make_export(ledger, ledger_signer)
            ledger.append(event_type="two", aggregate_id="x", payload={"v": 2})
            new_export, latest_checkpoint = make_export(ledger, ledger_signer)
        store.publish_export(old_export, trusted_signing_keys=trusted(ledger_signer))
        store.publish_export(new_export, trusted_signing_keys=trusted(ledger_signer))
        # Retrying an older accepted publication is idempotent and cannot move the head.
        old_retry = store.publish_export(old_export, trusted_signing_keys=trusted(ledger_signer))
        assert old_retry.head_sequence == 1
        assert store.latest()["checkpoint"]["checkpoint_hash"] == latest_checkpoint.checkpoint_hash

        fork = tmp_path / "fork.sqlite"
        with EvidenceLedger(fork) as other:
            other.append(event_type="one", aggregate_id="x", payload={"v": 1})
            other.append(event_type="different-two", aggregate_id="x", payload={"v": 999})
            fork_export, _ = make_export(other, ledger_signer)
        with pytest.raises(AnchorRejected, match="same sequence"):
            store.publish_export(fork_export, trusted_signing_keys=trusted(ledger_signer))
        assert store.latest()["checkpoint"]["checkpoint_hash"] == latest_checkpoint.checkpoint_hash
    finally:
        store.close()


def test_anchor_store_requires_new_export_to_extend_previous_anchored_hash(tmp_path):
    ledger_signer, provider_signer = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider_signer)
    try:
        with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
            ledger.append(event_type="first", aggregate_id="x", payload={"v": 1})
            first_export, _ = make_export(ledger, ledger_signer)
        store.publish_export(first_export, trusted_signing_keys=trusted(ledger_signer))
        # A separately constructed ledger has the same length but a different sequence-1 hash.
        with EvidenceLedger(tmp_path / "other.sqlite") as other:
            other.append(event_type="unrelated", aggregate_id="y", payload={"v": 2})
            other.append(event_type="second", aggregate_id="y", payload={"v": 3})
            divergent, _ = make_export(other, ledger_signer)
        with pytest.raises(AnchorRejected, match="does not extend"):
            store.publish_export(divergent, trusted_signing_keys=trusted(ledger_signer))
    finally:
        store.close()


def test_anchor_store_rejects_untrusted_or_revoked_checkpoint_key(tmp_path):
    signer, wrong, provider = Ed25519Signer.generate(), Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider)
    try:
        with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={})
            export, _ = make_export(ledger, signer)
        with pytest.raises(AnchorRejected, match="failed verification"):
            store.publish_export(export, trusted_signing_keys=trusted(wrong))
        with pytest.raises(AnchorRejected, match="revoked or suspended"):
            store.publish_export(export, trusted_signing_keys=trusted(signer),
                                 revoked_signing_key_ids=frozenset({signer.key_id}))
    finally:
        store.close()


def test_recovery_accepts_exact_external_head_and_rejects_older_export(tmp_path):
    signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider)
    try:
        with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
            old_export, _ = make_export(ledger, signer)
            store.publish_export(old_export, trusted_signing_keys=trusted(signer))
            ledger.append(event_type="two", aggregate_id="x", payload={"v": 2})
            latest_export, _ = make_export(ledger, signer)
            store.publish_export(latest_export, trusted_signing_keys=trusted(signer))
        latest = store.latest()
        class Client:
            pinned_provider_key_id = provider.key_id
            pinned_provider_public_key = provider.public_key_bytes
            def latest(self):
                return latest_value
        latest_value = latest
        accepted = verify_recovery_export(
            latest_export, Client(), trusted_signing_keys=trusted(signer)
        )
        assert accepted["checkpoint"]["checkpoint_hash"] == latest["checkpoint"]["checkpoint_hash"]
        with pytest.raises(RollbackDetected):
            verify_recovery_export(old_export, Client(), trusted_signing_keys=trusted(signer))
    finally:
        store.close()


def test_recovery_fails_closed_without_external_anchor(tmp_path):
    signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="x", payload={})
        export, _ = make_export(ledger, signer)
    class EmptyClient:
        def latest(self):
            return None
    with pytest.raises(AnchorRejected, match="no independent anchor"):
        verify_recovery_export(export, EmptyClient(), trusted_signing_keys=trusted(signer))


def test_https_client_requires_explicit_https_and_provider_pin():
    signer = Ed25519Signer.generate()
    with pytest.raises(ValueError, match="HTTPS"):
        AnchorHTTPClient("http://anchor.example", provider_id="anchor-a",
                         pinned_provider_public_key=signer.public_key_bytes, bearer_token="secret")
    with pytest.raises(ValueError, match="32 bytes"):
        AnchorHTTPClient("https://anchor.example", provider_id="anchor-a",
                         pinned_provider_public_key=b"short", bearer_token="secret")


class FakeResponse:
    status = 200
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, size=-1):
        return self.payload if size < 0 else self.payload[:size]


def test_https_client_sends_bearer_token_and_verifies_provider_signature(tmp_path):
    ledger_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="x", payload={})
        export, checkpoint = make_export(ledger, ledger_signer)
    from cal import AnchorReceipt
    receipt = AnchorReceipt.create(checkpoint, "anchor-a", provider)
    seen = {}
    def opener(request, timeout):
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        seen["timeout"] = timeout
        payload = json.dumps({"checkpoint": checkpoint.to_dict(),
                              "receipt": receipt.to_dict()}).encode()
        return FakeResponse(payload)
    client = AnchorHTTPClient(
        "https://anchor.example", provider_id="anchor-a",
        pinned_provider_public_key=provider.public_key_bytes,
        bearer_token="test-token", opener=opener,
    )
    returned = client.publish_export(export)
    assert returned == receipt
    assert seen["url"] == "https://anchor.example/v1/checkpoints"
    assert seen["auth"] == "Bearer test-token"


def test_anchor_store_database_survives_reopen(tmp_path):
    ledger_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    path = tmp_path / "anchor.sqlite"
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="x", payload={})
        export, checkpoint = make_export(ledger, ledger_signer)
    first = AnchorStore(path, provider_id="anchor-a", signer=provider)
    receipt = first.publish_export(export, trusted_signing_keys=trusted(ledger_signer))
    first.close()
    reopened = AnchorStore(path, provider_id="anchor-a", signer=provider)
    try:
        assert reopened.latest()["receipt"] == receipt.to_dict()
        assert reopened.latest()["checkpoint"]["checkpoint_hash"] == checkpoint.checkpoint_hash
    finally:
        reopened.close()


def test_verified_recovery_rebuilds_fresh_ledger_atomically(tmp_path):
    signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider)
    try:
        with EvidenceLedger(tmp_path / "source.sqlite") as source:
            source.append(event_type="one", aggregate_id="x", payload={"a": 1})
            source.append(event_type="two", aggregate_id="x", payload={"b": 2})
            export, checkpoint = make_export(source, signer)
        store.publish_export(export, trusted_signing_keys=trusted(signer))
        latest = store.latest()

        class Client:
            pinned_provider_key_id = provider.key_id
            pinned_provider_public_key = provider.public_key_bytes
            def latest(self):
                return latest_value
        latest_value = latest

        destination = tmp_path / "restored.sqlite"
        result = restore_evidence_export(
            export, destination, Client(), trusted_signing_keys=trusted(signer)
        )
        assert result.event_count == 2
        assert result.head_hash == checkpoint.head_hash
        with EvidenceLedger(destination) as restored:
            check = restored.verify()
            assert check.valid
            assert check.event_count == 2
            assert check.last_hash == checkpoint.head_hash
        with pytest.raises(FileExistsError):
            restore_evidence_export(
                export, destination, Client(), trusted_signing_keys=trusted(signer)
            )
    finally:
        store.close()


def test_recovery_refuses_existing_destination_before_mutation(tmp_path):
    signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider)
    try:
        with EvidenceLedger(tmp_path / "source.sqlite") as ledger:
            ledger.append(event_type="one", aggregate_id="x", payload={})
            export, _ = make_export(ledger, signer)
        store.publish_export(export, trusted_signing_keys=trusted(signer))
        latest = store.latest()
        class Client:
            pinned_provider_key_id = provider.key_id
            pinned_provider_public_key = provider.public_key_bytes
            def latest(self):
                return latest
        destination = tmp_path / "already-there.sqlite"
        destination.write_text("preserve me")
        with pytest.raises(FileExistsError):
            restore_evidence_export(
                export, destination, Client(), trusted_signing_keys=trusted(signer)
            )
        assert destination.read_text() == "preserve me"
    finally:
        store.close()


def test_http_anchor_service_authenticates_and_serves_persisted_receipts(tmp_path):
    ledger_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=provider)
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="x", payload={"v": 1})
        export, checkpoint = make_export(ledger, ledger_signer)
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        make_anchor_handler(
            store, trusted_signing_keys=trusted(ledger_signer), bearer_token="test-secret"
        ),
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        connection.request("GET", "/v1/latest")
        unauthorized = connection.getresponse()
        assert unauthorized.status == 401
        unauthorized.read()

        body = canonical_json({
            "evidence_export_b64": base64.b64encode(export).decode("ascii")
        })
        connection.request(
            "POST", "/v1/checkpoints", body=body,
            headers={"Authorization": "Bearer test-secret", "Content-Type": "application/json"},
        )
        published = connection.getresponse()
        assert published.status == 200
        response = json.loads(published.read())
        assert response["checkpoint"]["checkpoint_hash"] == checkpoint.checkpoint_hash

        connection.request("GET", "/v1/latest", headers={"Authorization": "Bearer test-secret"})
        latest = connection.getresponse()
        assert latest.status == 200
        assert json.loads(latest.read())["receipt"] == response["receipt"]
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
        store.close()


def test_anchor_server_rejects_public_wildcard_bind(tmp_path):
    signer = Ed25519Signer.generate()
    store = AnchorStore(tmp_path / "anchor.sqlite", provider_id="anchor-a", signer=signer)
    try:
        with pytest.raises(ValueError, match="loopback/private"):
            serve_anchor_store(
                store, host="0.0.0.0", port=0,
                trusted_signing_keys=trusted(signer), bearer_token="token",
            )
    finally:
        store.close()


def test_https_client_rejects_oversized_response():
    signer = Ed25519Signer.generate()
    client = AnchorHTTPClient(
        "https://anchor.example", provider_id="anchor-a",
        pinned_provider_public_key=signer.public_key_bytes,
        bearer_token="test-token",
        opener=lambda request, timeout: FakeResponse(b"x" * 65_537),
    )
    from cal import AnchorUnavailable
    with pytest.raises(AnchorUnavailable, match="64 KiB"):
        client.latest()


def test_https_client_rejects_non_finite_timeout():
    signer = Ed25519Signer.generate()
    for timeout in (float("nan"), float("inf"), 0, -1):
        with pytest.raises(ValueError, match="finite positive"):
            AnchorHTTPClient(
                "https://anchor.example", provider_id="anchor-a",
                pinned_provider_public_key=signer.public_key_bytes,
                bearer_token="test-token", timeout=timeout,
            )
