import json

import pytest

from cal import Ed25519Signer, EvidenceLedger, LedgerCheckpoint
from cal.anchoring import AnchorReceipt
from cal.witnessing import (
    WitnessBundle,
    WitnessRejected,
    verify_checkpoint_progression,
    verify_witness_bundle,
)


def _trusted(signer):
    return {signer.key_id: signer.public_key_bytes}


def _checkpoint(ledger, signer):
    return LedgerCheckpoint.create(ledger, signer, issued_at="2026-12-08T12:00:00Z")


def _receipt(checkpoint, provider_id, signer):
    return AnchorReceipt.create(
        checkpoint, provider_id, signer, anchored_at="2026-12-08T12:01:00Z"
    ).to_dict()


def _provider_trust(*pairs):
    return {provider_id: _trusted(signer) for provider_id, signer in pairs}


def test_two_of_three_witness_bundle_round_trips_and_verifies_offline(tmp_path):
    cal_signer = Ed25519Signer.generate()
    providers = [(f"provider-{i}", Ed25519Signer.generate()) for i in range(3)]
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="task.created", aggregate_id="t-1", payload={"load": 5})
        checkpoint = _checkpoint(ledger, cal_signer)
    receipts = [_receipt(checkpoint, provider_id, signer) for provider_id, signer in providers[:2]]
    bundle = WitnessBundle.create(checkpoint.to_dict(), receipts)
    raw = bundle.to_bytes()
    restored = WitnessBundle.from_bytes(raw)
    result = verify_witness_bundle(
        restored,
        trusted_provider_keys=_provider_trust(*providers),
        required_witnesses=2,
        expected_provider_ids=[item[0] for item in providers],
    )
    assert result.valid
    assert result.provider_ids == ("provider-0", "provider-1")
    assert result.checkpoint_hash == checkpoint.checkpoint_hash
    assert verify_witness_bundle(
        raw,
        trusted_provider_keys=_provider_trust(*providers),
        required_witnesses=2,
    ) == result


def test_witness_threshold_below_required_is_rejected(tmp_path):
    cal_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={})
        checkpoint = _checkpoint(ledger, cal_signer)
    bundle = WitnessBundle.create(
        checkpoint.to_dict(), [_receipt(checkpoint, "provider-a", provider)]
    )
    with pytest.raises(WitnessRejected, match="threshold not met"):
        verify_witness_bundle(
            bundle,
            trusted_provider_keys={"provider-a": _trusted(provider), "provider-b": _trusted(Ed25519Signer.generate())},
            required_witnesses=2,
        )


def test_duplicate_provider_receipts_are_rejected(tmp_path):
    cal_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={})
        checkpoint = _checkpoint(ledger, cal_signer)
    receipt = _receipt(checkpoint, "provider-a", provider)
    bundle = WitnessBundle(1, checkpoint.to_dict(), (receipt, receipt))
    with pytest.raises(WitnessRejected, match="duplicate receipt"):
        verify_witness_bundle(
            bundle, trusted_provider_keys={"provider-a": _trusted(provider)},
            required_witnesses=1,
        )


def test_same_signing_key_cannot_impersonate_two_providers(tmp_path):
    cal_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={})
        checkpoint = _checkpoint(ledger, cal_signer)
    receipts = [
        _receipt(checkpoint, "provider-a", provider),
        _receipt(checkpoint, "provider-b", provider),
    ]
    bundle = WitnessBundle.create(checkpoint.to_dict(), receipts)
    trust = {"provider-a": _trusted(provider), "provider-b": _trusted(provider)}
    with pytest.raises(WitnessRejected, match="configured for multiple providers"):
        verify_witness_bundle(bundle, trusted_provider_keys=trust, required_witnesses=2)


def test_unknown_provider_is_rejected(tmp_path):
    cal_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={})
        checkpoint = _checkpoint(ledger, cal_signer)
    bundle = WitnessBundle.create(
        checkpoint.to_dict(), [_receipt(checkpoint, "unlisted", provider)]
    )
    with pytest.raises(WitnessRejected, match="not trusted"):
        verify_witness_bundle(
            bundle, trusted_provider_keys={"known": _trusted(Ed25519Signer.generate())},
            required_witnesses=1,
        )


def test_tampered_receipt_signature_is_rejected(tmp_path):
    cal_signer, provider = Ed25519Signer.generate(), Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="created", aggregate_id="a", payload={})
        checkpoint = _checkpoint(ledger, cal_signer)
    receipt = _receipt(checkpoint, "provider-a", provider)
    receipt["head_hash"] = "f" * 64
    bundle = WitnessBundle.create(checkpoint.to_dict(), [receipt])
    with pytest.raises(WitnessRejected, match="receipt rejected"):
        verify_witness_bundle(
            bundle, trusted_provider_keys={"provider-a": _trusted(provider)},
            required_witnesses=1,
        )


def test_receipts_for_different_checkpoints_cannot_form_a_quorum(tmp_path):
    cal_signer, p1, p2 = (Ed25519Signer.generate() for _ in range(3))
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={})
        first = _checkpoint(ledger, cal_signer)
        ledger.append(event_type="two", aggregate_id="a", payload={})
        second = _checkpoint(ledger, cal_signer)
    receipts = [
        _receipt(first, "provider-a", p1),
        _receipt(second, "provider-b", p2),
    ]
    bundle = WitnessBundle.create(first.to_dict(), receipts)
    with pytest.raises(WitnessRejected, match="receipt rejected"):
        verify_witness_bundle(
            bundle,
            trusted_provider_keys={"provider-a": _trusted(p1), "provider-b": _trusted(p2)},
            required_witnesses=2,
        )


def test_checkpoint_progression_accepts_valid_extension_and_idempotence(tmp_path):
    cal_signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={"n": 1})
        first = _checkpoint(ledger, cal_signer)
        ledger.append(event_type="two", aggregate_id="a", payload={"n": 2})
        second = _checkpoint(ledger, cal_signer)
        events = [
            {
                "sequence": item.sequence,
                "event_type": item.event_type,
                "aggregate_id": item.aggregate_id,
                "payload": dict(item.payload),
                "previous_hash": item.previous_hash,
                "event_hash": item.event_hash,
            }
            for item in ledger.replay()
        ]
    result = verify_checkpoint_progression(first.to_dict(), second.to_dict(), events)
    assert result.status == "ADVANCED"
    assert result.extension_verified
    unchanged = verify_checkpoint_progression(second.to_dict(), second.to_dict(), events)
    assert unchanged.status == "UNCHANGED"


def test_checkpoint_progression_rejects_rollback_and_same_sequence_fork(tmp_path):
    cal_signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={})
        first = _checkpoint(ledger, cal_signer)
        ledger.append(event_type="two", aggregate_id="a", payload={})
        second = _checkpoint(ledger, cal_signer)
        events = [
            {
                "sequence": item.sequence,
                "event_type": item.event_type,
                "aggregate_id": item.aggregate_id,
                "payload": dict(item.payload),
                "previous_hash": item.previous_hash,
                "event_hash": item.event_hash,
            }
            for item in ledger.replay()
        ]
    with pytest.raises(WitnessRejected, match="rollback"):
        verify_checkpoint_progression(second.to_dict(), first.to_dict(), events[:1])
    fork = first.to_dict()
    fork["checkpoint_hash"] = "f" * 64
    with pytest.raises(WitnessRejected, match="fork"):
        verify_checkpoint_progression(first.to_dict(), fork, events[:1])


def test_checkpoint_progression_rejects_non_extending_or_tampered_history(tmp_path):
    cal_signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={"n": 1})
        first = _checkpoint(ledger, cal_signer)
        ledger.append(event_type="two", aggregate_id="a", payload={"n": 2})
        second = _checkpoint(ledger, cal_signer)
        events = [
            {
                "sequence": item.sequence,
                "event_type": item.event_type,
                "aggregate_id": item.aggregate_id,
                "payload": dict(item.payload),
                "previous_hash": item.previous_hash,
                "event_hash": item.event_hash,
            }
            for item in ledger.replay()
        ]
    altered = json.loads(json.dumps(events))
    altered[0]["payload"]["n"] = 999
    with pytest.raises(WitnessRejected, match="hash mismatch"):
        verify_checkpoint_progression(first.to_dict(), second.to_dict(), altered)
    non_extension = json.loads(json.dumps(events))
    non_extension[0]["event_hash"] = "e" * 64
    with pytest.raises(WitnessRejected):
        verify_checkpoint_progression(first.to_dict(), second.to_dict(), non_extension)


def test_unchanged_checkpoint_still_requires_valid_event_history(tmp_path):
    cal_signer = Ed25519Signer.generate()
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(event_type="one", aggregate_id="a", payload={"n": 1})
        checkpoint = _checkpoint(ledger, cal_signer)
        events = [
            {
                "sequence": item.sequence,
                "event_type": item.event_type,
                "aggregate_id": item.aggregate_id,
                "payload": dict(item.payload),
                "previous_hash": item.previous_hash,
                "event_hash": item.event_hash,
            }
            for item in ledger.replay()
        ]
    altered = json.loads(json.dumps(events))
    altered[0]["payload"]["n"] = 99
    with pytest.raises(WitnessRejected, match="hash mismatch"):
        verify_checkpoint_progression(checkpoint.to_dict(), checkpoint.to_dict(), altered)
