from types import SimpleNamespace

from cal import EvidenceLedger


def test_identical_attestation_is_persisted_once(tmp_path):
    attestation = SimpleNamespace(
        manifest_hash="manifest-hash",
        attestation_hash="attestation-hash",
        artifacts=[
            SimpleNamespace(role="solver", sha256="a" * 64, size_bytes=10)
        ],
        artifact_hashes={"solver": "a" * 64},
    )
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        first = ledger.append_artifact_attestation(
            task_id="same-task", attestation=attestation
        )
        second = ledger.append_artifact_attestation(
            task_id="same-task", attestation=attestation
        )
        assert first.sequence == second.sequence
        events = ledger.replay(aggregate_id="same-task")
        assert [event.event_type for event in events] == ["cal.artifact.attested"]
        assert ledger.verify().valid
