import json

import pytest

from cal import (
    AnchorReceipt, Ed25519Signer, EvidenceExport, EvidenceLedger,
    LedgerCheckpoint, append_key_rotation, publish_checkpoint,
    verify_anchor_receipt, verify_checkpoint,
)


def trusted(signer):
    return {signer.key_id: signer.public_key_bytes}


def test_signed_checkpoint_and_portable_export_verify_offline(tmp_path):
    signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="task.created", aggregate_id="task-1", payload={"load": 12})
        ledger.append(event_type="task.verified", aggregate_id="task-1", payload={"verdict": "PASS"})
        checkpoint = LedgerCheckpoint.create(ledger, signer, issued_at="2026-12-08T12:00:00Z")
        assert verify_checkpoint(checkpoint, trusted(signer))[0]
        package = EvidenceExport.create(ledger, checkpoint)
    result = EvidenceExport.verify(package, trusted(signer))
    assert result.valid, result.errors
    assert result.event_count == 2
    assert result.head_sequence == 2


def test_checkpoint_rejects_wrong_key_and_tampered_fields(tmp_path):
    signer, wrong = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={"x": 1})
        checkpoint = LedgerCheckpoint.create(ledger, signer)
    assert not verify_checkpoint(checkpoint, trusted(wrong))[0]
    changed = checkpoint.to_dict()
    changed["head_hash"] = "f" * 64
    assert not verify_checkpoint(changed, trusted(signer))[0]


def test_portable_export_detects_event_tampering(tmp_path):
    signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={"x": 1})
        checkpoint = LedgerCheckpoint.create(ledger, signer)
        document = json.loads(EvidenceExport.create(ledger, checkpoint))
    document["events"][0]["payload"]["x"] = 99
    raw = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    result = EvidenceExport.verify(raw, trusted(signer))
    assert not result.valid
    assert any("event hash mismatch" in error for error in result.errors)


def test_export_rejects_truncated_event_history(tmp_path):
    signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={})
        ledger.append(event_type="two", aggregate_id="a", payload={})
        checkpoint = LedgerCheckpoint.create(ledger, signer)
        document = json.loads(EvidenceExport.create(ledger, checkpoint))
    document["events"].pop()
    raw = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    result = EvidenceExport.verify(raw, trusted(signer))
    assert not result.valid


def test_key_rotation_is_signed_by_old_key_and_verified_offline(tmp_path):
    old, new = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="before-rotation", aggregate_id="a", payload={"n": 1})
        rotation = append_key_rotation(ledger, old, new, issued_at="2026-12-08T12:01:00Z")
        assert rotation.sequence == 2
        ledger.append(event_type="after-rotation", aggregate_id="a", payload={"n": 2})
        checkpoint = LedgerCheckpoint.create(ledger, new, issued_at="2026-12-08T12:02:00Z")
        package = EvidenceExport.create(ledger, checkpoint)
    result = EvidenceExport.verify(package, trusted(old))
    assert result.valid, result.errors
    assert not EvidenceExport.verify(package, trusted(new)).valid


class ExternalAnchor:
    def __init__(self, signer):
        self.signer = signer

    def publish(self, checkpoint):
        cp = LedgerCheckpoint(
            checkpoint["schema_version"], checkpoint["head_sequence"], checkpoint["head_hash"],
            checkpoint["event_count"], checkpoint["issued_at"], checkpoint["key_id"],
            checkpoint["signature"], checkpoint["checkpoint_hash"],
        )
        return AnchorReceipt.create(cp, "independent-test-anchor", self.signer).to_dict()


def test_external_anchor_receipt_is_authenticated_and_bound(tmp_path):
    signer, provider_signer = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={"x": 1})
        checkpoint = LedgerCheckpoint.create(ledger, signer)
        receipt = publish_checkpoint(checkpoint, ExternalAnchor(provider_signer), trusted(provider_signer))
        assert verify_anchor_receipt(receipt, checkpoint, trusted(provider_signer))[0]
        package = EvidenceExport.create(ledger, checkpoint, anchor_receipt=receipt)
    result = EvidenceExport.verify(
        package, trusted(signer), trusted_provider_keys=trusted(provider_signer)
    )
    assert result.valid, result.errors
    altered = receipt.to_dict()
    altered["head_sequence"] += 1
    assert not verify_anchor_receipt(altered, checkpoint, trusted(provider_signer))[0]


def test_export_with_anchor_requires_provider_trust_key(tmp_path):
    signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={})
        checkpoint = LedgerCheckpoint.create(ledger, signer)
        receipt = AnchorReceipt.create(checkpoint, "anchor", provider)
        package = EvidenceExport.create(ledger, checkpoint, anchor_receipt=receipt)
    result = EvidenceExport.verify(package, trusted(signer))
    assert not result.valid
    assert any("provider trust keys" in error for error in result.errors)


def test_cannot_export_checkpoint_for_stale_ledger_head(tmp_path):
    signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={})
        checkpoint = LedgerCheckpoint.create(ledger, signer)
        ledger.append(event_type="two", aggregate_id="a", payload={})
        with pytest.raises(ValueError, match="current ledger head"):
            EvidenceExport.create(ledger, checkpoint)
