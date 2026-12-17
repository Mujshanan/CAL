import os
import sqlite3
from multiprocessing import Process
from concurrent.futures import ThreadPoolExecutor

import pytest

from cal import EvidenceLedger
from cal.ledger import CRTReplayRejected


def test_append_persists_across_close_and_reopen(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        first = ledger.append(
            event_type="task.created",
            aggregate_id="task-1",
            payload={"inputs": {"load": 12.5}, "version": "v1"},
        )
        second = ledger.append(
            event_type="task.verified",
            aggregate_id="task-1",
            payload={"verdict": "PASS", "evidence_hash": "abc"},
        )
        assert second.sequence == first.sequence + 1
        assert second.previous_hash == first.event_hash

    with EvidenceLedger(path) as reopened:
        events = reopened.replay()
        assert [event.event_type for event in events] == [
            "task.created", "task.verified"
        ]
        assert reopened.verify().valid


def test_replay_can_filter_by_aggregate(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(event_type="a", aggregate_id="task-a", payload={"n": 1})
        ledger.append(event_type="b", aggregate_id="task-b", payload={"n": 2})
        ledger.append(event_type="c", aggregate_id="task-a", payload={"n": 3})
        assert [event.sequence for event in ledger.replay(aggregate_id="task-a")] == [1, 3]


def test_ordinary_sql_update_and_delete_are_rejected(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        ledger.append(event_type="created", aggregate_id="task-1", payload={"x": 1})
        with pytest.raises(sqlite3.IntegrityError):
            ledger._connection.execute(
                "UPDATE ledger_events SET payload_json = '{}' WHERE sequence = 1"
            )
        with pytest.raises(sqlite3.IntegrityError):
            ledger._connection.execute("DELETE FROM ledger_events WHERE sequence = 1")


def test_payload_tampering_is_detected_even_if_trigger_is_bypassed(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        ledger.append(event_type="created", aggregate_id="task-1", payload={"x": 1})
        ledger._connection.execute("DROP TRIGGER ledger_events_no_update")
        ledger._connection.execute(
            "UPDATE ledger_events SET payload_json = '{\"x\":2}' WHERE sequence = 1"
        )
        result = ledger.verify()
        assert not result.valid
        assert any("hash mismatch" in error for error in result.errors)


def test_deleted_tail_is_detected_by_persisted_head(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        ledger.append(event_type="created", aggregate_id="task-1", payload={"x": 1})
        ledger._connection.execute("DROP TRIGGER ledger_events_no_delete")
        ledger._connection.execute("DELETE FROM ledger_events WHERE sequence = 1")
        result = ledger.verify()
        assert not result.valid
        assert any("head" in error for error in result.errors)


def test_failed_append_does_not_advance_ledger_head(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(ValueError):
            ledger.append(event_type="bad", aggregate_id="task-1", payload={"x": float("nan")})
        assert ledger.replay() == ()
        assert ledger.verify().valid


def test_sequence_and_hash_chain_detect_middle_event_removal(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        for number in range(3):
            ledger.append(
                event_type="event",
                aggregate_id="task-1",
                payload={"number": number},
            )
        ledger._connection.execute("DROP TRIGGER ledger_events_no_delete")
        ledger._connection.execute("DELETE FROM ledger_events WHERE sequence = 2")
        result = ledger.verify()
        assert not result.valid
        assert any("sequence gap" in error for error in result.errors)


def test_schema_version_is_checked(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        ledger._connection.execute("PRAGMA user_version = 99")
    with pytest.raises(RuntimeError):
        EvidenceLedger(path)


def _crt_payload(certificate_hash, decision_hash):
    return {
        "source_certificate_hash": certificate_hash,
        "decision_hash": decision_hash,
        "source_revision_hash": "c" * 64,
        "target_revision_hash": "d" * 64,
        "debit_units": 25,
        "remaining_slack_units": 75,
    }


def test_crt_transfer_append_is_single_use_for_both_identities(tmp_path):
    certificate_hash = "a" * 64
    decision_hash = "b" * 64
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        event = ledger._append_crt_transfer_once(
            certificate_hash=certificate_hash,
            decision_hash=decision_hash,
            payload=_crt_payload(certificate_hash, decision_hash),
        )
        assert event.event_type == "cal.crt.transfer.committed"
        assert event.aggregate_id == certificate_hash
        assert ledger.verify().valid

        with pytest.raises(CRTReplayRejected) as duplicate_certificate:
            ledger._append_crt_transfer_once(
                certificate_hash=certificate_hash,
                decision_hash="e" * 64,
                payload=_crt_payload(certificate_hash, "e" * 64),
            )
        assert duplicate_certificate.value.reason == "CERTIFICATE_ALREADY_CONSUMED"

        with pytest.raises(CRTReplayRejected) as duplicate_decision:
            ledger._append_crt_transfer_once(
                certificate_hash="f" * 64,
                decision_hash=decision_hash,
                payload=_crt_payload("f" * 64, decision_hash),
            )
        assert duplicate_decision.value.reason == "DECISION_ALREADY_CONSUMED"
        assert len(ledger.replay()) == 1
        assert ledger.verify().valid


def test_concurrent_crt_commit_attempts_consume_identity_exactly_once(tmp_path):
    path = tmp_path / "concurrent-evidence.sqlite"
    certificate_hash = "a" * 64

    def attempt(decision_hash):
        with EvidenceLedger(path) as ledger:
            try:
                ledger._append_crt_transfer_once(
                    certificate_hash=certificate_hash,
                    decision_hash=decision_hash,
                    payload=_crt_payload(certificate_hash, decision_hash),
                )
                return "COMMITTED"
            except CRTReplayRejected as exc:
                return exc.reason

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, ["b" * 64, "e" * 64]))

    assert outcomes.count("COMMITTED") == 1
    assert outcomes.count("CERTIFICATE_ALREADY_CONSUMED") == 1
    with EvidenceLedger(path) as ledger:
        assert len(ledger.replay()) == 1
        assert ledger.verify().valid


def test_generic_append_cannot_bypass_crt_transfer_adapter(tmp_path):
    certificate_hash = "a" * 64
    decision_hash = "b" * 64
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger._append_crt_transfer_once(
            certificate_hash=certificate_hash,
            decision_hash=decision_hash,
            payload=_crt_payload(certificate_hash, decision_hash),
        )
        with pytest.raises(CRTReplayRejected) as bypass:
            ledger.append(
                event_type="cal.crt.transfer.committed",
                aggregate_id=certificate_hash,
                payload=_crt_payload(certificate_hash, decision_hash),
            )
        assert bypass.value.reason == "CRT_TRANSFER_REQUIRES_VERIFIED_ADAPTER"
        assert len(ledger.replay()) == 1
        assert ledger.verify().valid


def test_crt_transfer_append_rejects_identity_mismatch_without_advancing_head(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(ValueError, match="source_certificate_hash"):
            ledger._append_crt_transfer_once(
                certificate_hash="a" * 64,
                decision_hash="b" * 64,
                payload=_crt_payload("c" * 64, "b" * 64),
            )
        assert ledger.replay() == ()
        assert ledger.verify().valid


def _crash_after_crt_event_insert(database_path):
    ledger = EvidenceLedger(database_path)
    append = ledger._append_in_transaction

    def append_then_crash(**kwargs):
        append(**kwargs)
        os._exit(73)

    ledger._append_in_transaction = append_then_crash
    certificate_hash = "a" * 64
    decision_hash = "b" * 64
    ledger._append_crt_transfer_once(
        certificate_hash=certificate_hash,
        decision_hash=decision_hash,
        payload=_crt_payload(certificate_hash, decision_hash),
    )


def test_crt_append_transaction_recovers_after_process_crash_before_commit(tmp_path):
    path = tmp_path / "crash-recovery.sqlite"
    process = Process(target=_crash_after_crt_event_insert, args=(str(path),))
    process.start()
    process.join(timeout=10)
    if process.is_alive():
        process.kill()
        process.join(timeout=5)
        pytest.fail("CRT ledger crash-recovery worker did not exit")
    assert process.exitcode == 73

    with EvidenceLedger(path) as ledger:
        assert ledger.replay() == ()
        assert ledger.verify().valid
        certificate_hash = "c" * 64
        decision_hash = "d" * 64
        committed = ledger._append_crt_transfer_once(
            certificate_hash=certificate_hash,
            decision_hash=decision_hash,
            payload=_crt_payload(certificate_hash, decision_hash),
        )
        assert committed.sequence == 1
        assert ledger.verify().valid
