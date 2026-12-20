"""SQLite-backed durable append-only evidence ledger for CAL-004.

The ledger provides transactional persistence and tamper-evidence for retained
records. It is not WORM storage and cannot defend against a privileged actor who
can rewrite the database, disable triggers, and recompute the chain.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .contracts import canonical_json, content_hash

_GENESIS_HASH = "0" * 64
_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class LedgerEvent:
    sequence: int
    event_type: str
    aggregate_id: str
    payload: Mapping[str, Any]
    previous_hash: str
    event_hash: str


@dataclass(frozen=True, slots=True)
class LedgerVerification:
    valid: bool
    event_count: int
    last_hash: str
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RunClosureVerification:
    valid: bool
    run_id: str
    task_id: str | None
    input_hash: str | None
    manifest_hash: str | None
    event_count: int
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProcessClosureVerification:
    valid: bool
    run_id: str
    task_id: str | None
    event_count: int
    errors: tuple[str, ...]


class CRTReplayRejected(RuntimeError):
    """A certificate or decision identity has already been consumed."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class EvidenceLedger:
    """Transactional SQLite event ledger with ordered replay and chain verification."""

    def __init__(self, path: str | Path, *, timeout: float = 5.0):
        self.path = str(path)
        self._connection = sqlite3.connect(
            self.path, timeout=timeout, isolation_level=None
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
        self._initialize()

    def _initialize(self) -> None:
        version = self._connection.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, _SCHEMA_VERSION):
            raise RuntimeError(f"unsupported evidence ledger schema version: {version}")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS ledger_state (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                last_sequence INTEGER NOT NULL,
                last_hash TEXT NOT NULL
            );
            INSERT OR IGNORE INTO ledger_state(singleton, last_sequence, last_hash)
            VALUES (1, 0, '0000000000000000000000000000000000000000000000000000000000000000');

            CREATE TABLE IF NOT EXISTS ledger_events (
                sequence INTEGER PRIMARY KEY,
                event_type TEXT NOT NULL,
                aggregate_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE
            );

            CREATE TRIGGER IF NOT EXISTS ledger_events_no_update
            BEFORE UPDATE ON ledger_events
            BEGIN
                SELECT RAISE(ABORT, 'evidence ledger events are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS ledger_events_no_delete
            BEFORE DELETE ON ledger_events
            BEGIN
                SELECT RAISE(ABORT, 'evidence ledger events are append-only');
            END;
            """
        )
        self._connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    @staticmethod
    def _is_sha256_identity(value: Any) -> bool:
        return (
            isinstance(value, str)
            and len(value) == 64
            and all(char in "0123456789abcdef" for char in value)
        )

    def _append_in_transaction(
        self,
        *,
        event_type: str,
        aggregate_id: str,
        payload: Mapping[str, Any],
    ) -> LedgerEvent:
        """Append while the caller holds the SQLite write transaction."""
        if not event_type.strip() or not aggregate_id.strip():
            raise ValueError("event_type and aggregate_id must not be empty")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        payload_json = canonical_json(dict(payload))
        payload_copy = json.loads(payload_json)
        state = self._connection.execute(
            "SELECT last_sequence, last_hash FROM ledger_state WHERE singleton = 1"
        ).fetchone()
        if state is None:
            raise RuntimeError("ledger state row is missing")
        sequence = state["last_sequence"] + 1
        previous_hash = state["last_hash"]
        hash_payload = {
            "schema_version": _SCHEMA_VERSION,
            "sequence": sequence,
            "event_type": event_type,
            "aggregate_id": aggregate_id,
            "payload": payload_copy,
            "previous_hash": previous_hash,
        }
        event_hash = content_hash(hash_payload)
        self._connection.execute(
            """
            INSERT INTO ledger_events
            (sequence, event_type, aggregate_id, payload_json, previous_hash, event_hash)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (sequence, event_type, aggregate_id, payload_json, previous_hash, event_hash),
        )
        self._connection.execute(
            "UPDATE ledger_state SET last_sequence = ?, last_hash = ? WHERE singleton = 1",
            (sequence, event_hash),
        )
        return LedgerEvent(
            sequence, event_type, aggregate_id, payload_copy, previous_hash, event_hash
        )

    def append(
        self,
        *,
        event_type: str,
        aggregate_id: str,
        payload: Mapping[str, Any],
    ) -> LedgerEvent:
        if event_type == "cal.crt.transfer.committed":
            raise CRTReplayRejected("CRT_TRANSFER_REQUIRES_VERIFIED_ADAPTER")
        if event_type == "cal.authorization":
            raise PermissionError("CAL authorization events require signed append_authorization_event")
        if event_type == "cal.override":
            raise PermissionError("CAL override events require signed append_override_event")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            event = self._append_in_transaction(
                event_type=event_type,
                aggregate_id=aggregate_id,
                payload=payload,
            )
            self._connection.execute("COMMIT")
        except Exception:
            self._connection.execute("ROLLBACK")
            raise
        return event

    def _append_crt_transfer_once(
        self,
        *,
        certificate_hash: str,
        decision_hash: str,
        payload: Mapping[str, Any],
    ) -> LedgerEvent:
        """Internal storage primitive; use the pinned sidecar adapter at the host boundary.

        The append-only ledger remains the source of truth; no parallel CRT ledger
        or mutable consumption table is introduced. BEGIN IMMEDIATE serializes
        competing writers before the replay scan and event append.
        """
        if not self._is_sha256_identity(certificate_hash):
            raise ValueError("certificate_hash must be lowercase SHA-256")
        if not self._is_sha256_identity(decision_hash):
            raise ValueError("decision_hash must be lowercase SHA-256")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        payload_copy = dict(payload)
        if payload_copy.get("source_certificate_hash") != certificate_hash:
            raise ValueError("payload source_certificate_hash does not match certificate_hash")
        if payload_copy.get("decision_hash") != decision_hash:
            raise ValueError("payload decision_hash does not match decision_hash")

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            integrity = self.verify()
            if not integrity.valid:
                raise RuntimeError(
                    "evidence ledger is not valid; refusing CRT transfer commit: "
                    + "; ".join(integrity.errors)
                )
            rows = self._connection.execute(
                """
                SELECT sequence, aggregate_id, payload_json
                FROM ledger_events
                WHERE event_type = 'cal.crt.transfer.committed'
                ORDER BY sequence
                """
            ).fetchall()
            for row in rows:
                try:
                    prior = json.loads(row["payload_json"])
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise RuntimeError(
                        "existing CRT transfer event is malformed; refusing further commits"
                    ) from exc
                if not isinstance(prior, dict):
                    raise RuntimeError(
                        "existing CRT transfer event is not an object; refusing further commits"
                    )
                if (
                    row["aggregate_id"] == certificate_hash
                    or prior.get("source_certificate_hash") == certificate_hash
                ):
                    raise CRTReplayRejected("CERTIFICATE_ALREADY_CONSUMED")
                if prior.get("decision_hash") == decision_hash:
                    raise CRTReplayRejected("DECISION_ALREADY_CONSUMED")

            event = self._append_in_transaction(
                event_type="cal.crt.transfer.committed",
                aggregate_id=certificate_hash,
                payload=payload_copy,
            )
            self._connection.execute("COMMIT")
        except Exception:
            self._connection.execute("ROLLBACK")
            raise
        return event

    def append_run_record(
        self, record: Any, *, run_id: str | None = None,
        manifest_hash: str | None = None,
        operation: str | None = None,
        authorization_event_hash: str | None = None,
        artifact_attestation_hash: str | None = None,
        artifact_hashes: Mapping[str, str] | None = None,
        runtime_bundle_hash: str | None = None,
        runtime_file_hashes: Mapping[str, str] | None = None,
        supervised_process_receipt_hash: str | None = None,
        supervised_bundle_hash: str | None = None,
        supervised_entrypoint: str | None = None,
        supervised_entrypoint_sha256: str | None = None,
    ) -> LedgerEvent:
        """Persist a CAL RunRecord without mutating its source object."""
        from dataclasses import asdict
        from enum import Enum

        data = asdict(record)

        def encode(value: Any) -> Any:
            if isinstance(value, Enum):
                return value.value
            if isinstance(value, dict):
                return {key: encode(item) for key, item in value.items()}
            if isinstance(value, (list, tuple)):
                return [encode(item) for item in value]
            return value

        payload = encode(data)
        payload["run_id"] = run_id
        payload["manifest_hash"] = manifest_hash
        payload["input_hash"] = record.input_hash
        payload["operation"] = operation
        payload["authorization_event_hash"] = authorization_event_hash
        payload["artifact_attestation_hash"] = artifact_attestation_hash
        payload["artifact_hashes"] = dict(artifact_hashes or {})
        payload["runtime_bundle_hash"] = runtime_bundle_hash
        payload["runtime_file_hashes"] = dict(runtime_file_hashes or {})
        payload["supervised_process_receipt_hash"] = supervised_process_receipt_hash
        payload["supervised_bundle_hash"] = supervised_bundle_hash
        payload["supervised_entrypoint"] = supervised_entrypoint
        payload["supervised_entrypoint_sha256"] = supervised_entrypoint_sha256
        return self.append(
            event_type="cal.run_record",
            aggregate_id=record.task_id,
            payload=payload,
        )

    def append_artifact_attestation(self, *, task_id: str, attestation: Any) -> LedgerEvent:
        """Persist the verified content-addressed artifact set without local paths."""
        payload = {
            "manifest_hash": attestation.manifest_hash,
            "attestation_hash": attestation.attestation_hash,
            "artifacts": [
                {
                    "role": item.role,
                    "sha256": item.sha256,
                    "size_bytes": item.size_bytes,
                }
                for item in attestation.artifacts
            ],
            "artifact_hashes": attestation.artifact_hashes,
        }
        return self.append(
            event_type="cal.artifact.attested",
            aggregate_id=task_id,
            payload=payload,
        )

    def append_runtime_attestation(
        self, *, task_id: str, runtime_attestation: Any
    ) -> LedgerEvent:
        """Persist measured runtime facts and source digests, excluding local paths."""
        payload = {
            "artifact_attestation_hash": runtime_attestation.artifact_attestation_hash,
            "runtime_facts": dict(runtime_attestation.runtime_facts),
            "bundle_hash": runtime_attestation.bundle_hash,
            "files": [
                {
                    "role": item.role,
                    "sha256": item.sha256,
                    "code_sha256": item.code_sha256,
                }
                for item in runtime_attestation.files
            ],
            "file_hashes": runtime_attestation.file_hashes,
        }
        return self.append(
            event_type="cal.runtime.measured",
            aggregate_id=task_id,
            payload=payload,
        )

    def append_authorization_event(
        self, event: Any, *, trusted_authority_public_keys: Mapping[str, bytes]
    ) -> LedgerEvent:
        """Atomically append a trusted signed authorization event exactly once."""
        from dataclasses import asdict
        from enum import Enum
        from .governance import AuthorizationEvent, verify_authorization_event_signature

        if not verify_authorization_event_signature(event, trusted_authority_public_keys):
            raise PermissionError("authorization event signature is invalid or untrusted")
        payload = asdict(event)
        payload = {
            key: value.value if isinstance(value, Enum) else value
            for key, value in payload.items()
        }
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            integrity = self.verify()
            if not integrity.valid:
                raise RuntimeError("evidence ledger integrity failed before authorization append")
            rows = self._connection.execute(
                """
                SELECT payload_json FROM ledger_events
                WHERE event_type = 'cal.authorization'
                ORDER BY sequence
                """
            ).fetchall()
            previous_hash = None
            for index, row in enumerate(rows):
                try:
                    prior = AuthorizationEvent(**json.loads(row["payload_json"]))
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise RuntimeError("persisted authorization history is malformed") from exc
                if (
                    prior.sequence != index
                    or prior.previous_event_hash != previous_hash
                    or not verify_authorization_event_signature(
                        prior, trusted_authority_public_keys
                    )
                ):
                    raise RuntimeError("persisted authorization history is invalid or untrusted")
                previous_hash = prior.event_hash
                if prior.event_hash == event.event_hash:
                    raise PermissionError("authorization event replay is rejected")
            if event.sequence != len(rows) or event.previous_event_hash != previous_hash:
                raise PermissionError("authorization event sequence is stale or discontinuous")
            ledger_event = self._append_in_transaction(
                event_type="cal.authorization",
                aggregate_id=event.task_id,
                payload=payload,
            )
            self._connection.execute("COMMIT")
        except Exception:
            self._connection.execute("ROLLBACK")
            raise
        return ledger_event

    def append_override_event(
        self, event: Any, *, trusted_authority_public_keys: Mapping[str, bytes]
    ) -> LedgerEvent:
        """Append an override only when it is bound to a trusted signed authorization."""
        from dataclasses import asdict
        from enum import Enum
        from .governance import AuthorizationEvent, verify_authorization_event_signature

        payload = asdict(event)
        payload = {
            key: value.value if isinstance(value, Enum) else value
            for key, value in payload.items()
        }
        unsigned_override = {key: value for key, value in payload.items() if key != "event_hash"}
        if content_hash(unsigned_override) != event.event_hash:
            raise PermissionError("override event hash is invalid")
        if not event.authorization_event_hash:
            raise PermissionError("override event lacks a signed authorization binding")

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            integrity = self.verify()
            if not integrity.valid:
                raise RuntimeError("evidence ledger integrity failed before override append")
            rows = self._connection.execute(
                """
                SELECT payload_json FROM ledger_events
                WHERE event_type = 'cal.authorization'
                ORDER BY sequence
                """
            ).fetchall()
            authorization_by_hash = {}
            previous_authorization_hash = None
            for index, row in enumerate(rows):
                try:
                    prior = AuthorizationEvent(**json.loads(row["payload_json"]))
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise RuntimeError("persisted authorization history is malformed") from exc
                if (
                    prior.sequence != index
                    or prior.previous_event_hash != previous_authorization_hash
                    or not verify_authorization_event_signature(prior, trusted_authority_public_keys)
                ):
                    raise RuntimeError("persisted authorization history is invalid or untrusted")
                authorization_by_hash[prior.event_hash] = prior
                previous_authorization_hash = prior.event_hash

            def has_matching_signed_authorization(override_payload: Mapping[str, Any]) -> bool:
                authorization = authorization_by_hash.get(
                    override_payload.get("authorization_event_hash")
                )
                action = override_payload.get("action")
                context_hash = content_hash({
                    "task_id": override_payload.get("task_id"),
                    "operation": override_payload.get("operation"),
                    "task_input_hash": override_payload.get("input_hash"),
                    "manifest_hash": override_payload.get("manifest_hash"),
                    "evidence_hash": override_payload.get("evidence_hash"),
                    "original_verdict": override_payload.get("original_verdict"),
                    "principal_id": override_payload.get("principal_id"),
                    "action": action,
                    "reason": override_payload.get("reason"),
                })
                return bool(
                    authorization is not None
                    and authorization.authorized
                    and authorization.task_id == override_payload.get("task_id")
                    and authorization.operation == override_payload.get("operation")
                    and authorization.input_hash == context_hash
                    and override_payload.get("authorization_context_hash") == context_hash
                    and authorization.manifest_hash == override_payload.get("manifest_hash")
                    and authorization.principal_id == override_payload.get("principal_id")
                    and authorization.action == action
                    and authorization.scope == f"override:{str(action).lower()}"
                )

            if not has_matching_signed_authorization(payload):
                raise PermissionError("override event is not bound to a matching signed authorization")

            override_rows = self._connection.execute(
                """
                SELECT payload_json FROM ledger_events
                WHERE event_type = 'cal.override'
                ORDER BY sequence
                """
            ).fetchall()
            previous_hash = None
            for index, row in enumerate(override_rows):
                prior_payload = json.loads(row["payload_json"])
                prior_hash = prior_payload.get("event_hash")
                prior_unsigned = {
                    key: value for key, value in prior_payload.items() if key != "event_hash"
                }
                if (
                    prior_payload.get("sequence") != index
                    or prior_payload.get("previous_event_hash") != previous_hash
                    or content_hash(prior_unsigned) != prior_hash
                    or not has_matching_signed_authorization(prior_payload)
                ):
                    raise RuntimeError("persisted override history is invalid or discontinuous")
                previous_hash = prior_hash
            if event.sequence != len(override_rows) or event.previous_event_hash != previous_hash:
                raise PermissionError("override event sequence is stale or discontinuous")
            if any(json.loads(row["payload_json"]).get("event_hash") == event.event_hash for row in override_rows):
                raise PermissionError("override event replay is rejected")
            ledger_event = self._append_in_transaction(
                event_type="cal.override",
                aggregate_id=event.task_id,
                payload=payload,
            )
            self._connection.execute("COMMIT")
        except Exception:
            self._connection.execute("ROLLBACK")
            raise
        return ledger_event

    def replay(self, *, aggregate_id: str | None = None) -> tuple[LedgerEvent, ...]:
        if aggregate_id is None:
            rows = self._connection.execute(
                "SELECT * FROM ledger_events ORDER BY sequence"
            ).fetchall()
        else:
            rows = self._connection.execute(
                "SELECT * FROM ledger_events WHERE aggregate_id = ? ORDER BY sequence",
                (aggregate_id,),
            ).fetchall()
        return tuple(
            LedgerEvent(
                row["sequence"],
                row["event_type"],
                row["aggregate_id"],
                json.loads(row["payload_json"]),
                row["previous_hash"],
                row["event_hash"],
            )
            for row in rows
        )

    def verify(self) -> LedgerVerification:
        errors: list[str] = []
        try:
            integrity = self._connection.execute("PRAGMA integrity_check").fetchall()
            if len(integrity) != 1 or integrity[0][0] != "ok":
                errors.append("SQLite integrity_check failed")
            rows = self._connection.execute(
                "SELECT * FROM ledger_events ORDER BY sequence"
            ).fetchall()
            previous_hash = _GENESIS_HASH
            expected_sequence = 1
            consumed_certificates: set[str] = set()
            consumed_decisions: set[str] = set()
            for row in rows:
                if row["sequence"] != expected_sequence:
                    errors.append(
                        f"sequence gap: expected {expected_sequence}, found {row['sequence']}"
                    )
                    break
                if row["previous_hash"] != previous_hash:
                    errors.append(f"previous-hash mismatch at sequence {expected_sequence}")
                    break
                try:
                    payload = json.loads(row["payload_json"])
                    if canonical_json(payload) != row["payload_json"]:
                        errors.append(f"non-canonical payload at sequence {expected_sequence}")
                        break
                    hash_payload = {
                        "schema_version": _SCHEMA_VERSION,
                        "sequence": row["sequence"],
                        "event_type": row["event_type"],
                        "aggregate_id": row["aggregate_id"],
                        "payload": payload,
                        "previous_hash": row["previous_hash"],
                    }
                    calculated = content_hash(hash_payload)
                except (TypeError, ValueError, json.JSONDecodeError):
                    errors.append(f"invalid payload at sequence {expected_sequence}")
                    break
                if row["event_type"] == "cal.crt.transfer.committed":
                    if not isinstance(payload, dict):
                        errors.append(f"CRT transfer payload is not an object at sequence {expected_sequence}")
                        break
                    certificate_hash = payload.get("source_certificate_hash")
                    decision_hash = payload.get("decision_hash")
                    if (
                        not self._is_sha256_identity(certificate_hash)
                        or not self._is_sha256_identity(decision_hash)
                        or row["aggregate_id"] != certificate_hash
                    ):
                        errors.append(f"invalid CRT transfer identity at sequence {expected_sequence}")
                        break
                    if certificate_hash in consumed_certificates:
                        errors.append(f"CRT certificate replay at sequence {expected_sequence}")
                        break
                    if decision_hash in consumed_decisions:
                        errors.append(f"CRT decision replay at sequence {expected_sequence}")
                        break
                    consumed_certificates.add(certificate_hash)
                    consumed_decisions.add(decision_hash)
                if calculated != row["event_hash"]:
                    errors.append(f"event-hash mismatch at sequence {expected_sequence}")
                    break
                previous_hash = row["event_hash"]
                expected_sequence += 1

            state = self._connection.execute(
                "SELECT last_sequence, last_hash FROM ledger_state WHERE singleton = 1"
            ).fetchone()
            if state is None:
                errors.append("ledger state row is missing")
            elif (
                state["last_sequence"] != len(rows)
                or state["last_hash"] != previous_hash
            ):
                errors.append("ledger state head does not match retained event chain")
            return LedgerVerification(
                not errors, len(rows), previous_hash, tuple(errors)
            )
        except sqlite3.DatabaseError as exc:
            return LedgerVerification(False, 0, _GENESIS_HASH, (str(exc),))

    def verify_run_closure(
        self, run_id: str, *, trusted_authority_public_keys: Mapping[str, bytes] | None = None
    ) -> RunClosureVerification:
        """Verify that one run closes over its authorization, manifest, outputs and verdict."""
        if not run_id.strip():
            raise ValueError("run_id must not be empty")
        errors: list[str] = []
        ledger_integrity = self.verify()
        if not ledger_integrity.valid:
            errors.extend(f"ledger integrity: {error}" for error in ledger_integrity.errors)
        run_events = [
            event for event in self.replay()
            if event.payload.get("run_id") == run_id
        ]
        process_types = {"cal.bundle.staged", "cal.process.started", "cal.process.completed"}
        core_events = [event for event in run_events if event.event_type not in process_types]
        expected_types = [
            "cal.run.started",
            "cal.execution.completed",
            "cal.verification.completed",
            "cal.run_record",
            "cal.run.completed",
        ]
        actual_types = [event.event_type for event in core_events]
        if actual_types != expected_types:
            errors.append(f"run event sequence mismatch: expected {expected_types}, found {actual_types}")
        actual_process_types = [event.event_type for event in run_events if event.event_type in process_types]
        start = core_events[0] if core_events else None
        supervised_bundle_hash = start.payload.get("supervised_bundle_hash") if start else None
        expected_process_types = [
            "cal.bundle.staged", "cal.process.started", "cal.process.completed"
        ] if supervised_bundle_hash else []
        if actual_process_types != expected_process_types:
            errors.append(
                f"supervised process event sequence mismatch: expected {expected_process_types}, found {actual_process_types}"
            )
        if supervised_bundle_hash and len(actual_process_types) == 3:
            process_events = [event for event in run_events if event.event_type in process_types]
            if not (
                core_events[0].sequence < process_events[0].sequence
                < process_events[1].sequence < process_events[2].sequence
                < core_events[1].sequence
            ):
                errors.append("supervised process evidence must follow run start and precede execution completion")
            process_closure = self.verify_supervised_execution(run_id)
            if not process_closure.valid:
                errors.extend(f"supervised process closure: {error}" for error in process_closure.errors)
        start = core_events[0] if core_events else None
        binding = dict(start.payload) if start else {}
        task_id = binding.get("task_id")
        input_hash = binding.get("input_hash")
        manifest_hash = binding.get("manifest_hash")
        if not task_id or not input_hash or not manifest_hash:
            errors.append("run identity is missing task, input, or version-manifest binding")

        artifact_attestation_hash = binding.get("artifact_attestation_hash")
        artifact_hashes = binding.get("artifact_hashes")
        artifact_events = [
            event for event in self.replay()
            if event.event_type == "cal.artifact.attested"
            and event.payload.get("attestation_hash") == artifact_attestation_hash
            and event.aggregate_id == task_id
        ]
        if not artifact_attestation_hash or len(artifact_events) != 1:
            errors.append("exactly one matching artifact attestation event is required")
        else:
            artifact_event = artifact_events[0]
            artifact_payload = dict(artifact_event.payload)
            if artifact_event.sequence >= (start.sequence if start else 0):
                errors.append("artifact attestation must precede run start")
            if artifact_payload.get("manifest_hash") != manifest_hash:
                errors.append("artifact attestation manifest does not match run manifest")
            if artifact_payload.get("artifact_hashes") != artifact_hashes:
                errors.append("artifact hashes do not match run identity")
            if content_hash({
                "manifest_hash": manifest_hash,
                "artifacts": artifact_payload.get("artifacts"),
            }) != artifact_attestation_hash:
                errors.append("artifact attestation content hash is invalid")

        runtime_bundle_hash = binding.get("runtime_bundle_hash")
        runtime_file_hashes = binding.get("runtime_file_hashes")
        runtime_events = [
            event for event in self.replay()
            if event.event_type == "cal.runtime.measured"
            and event.aggregate_id == task_id
            and event.payload.get("bundle_hash") == runtime_bundle_hash
        ]
        if not runtime_bundle_hash or len(runtime_events) != 1:
            errors.append("exactly one matching measured runtime event is required")
        else:
            runtime_event = runtime_events[0]
            runtime_payload = dict(runtime_event.payload)
            if runtime_event.sequence >= (start.sequence if start else 0):
                errors.append("measured runtime event must precede run start")
            if runtime_payload.get("artifact_attestation_hash") != artifact_attestation_hash:
                errors.append("measured runtime is bound to a different artifact attestation")
            if runtime_payload.get("file_hashes") != runtime_file_hashes:
                errors.append("measured runtime file hashes do not match run identity")
            files_payload = runtime_payload.get("files", [])
            expected_runtime_hash = content_hash({
                "artifact_attestation_hash": artifact_attestation_hash,
                "runtime_facts": runtime_payload.get("runtime_facts"),
                "files": files_payload,
            })
            if expected_runtime_hash != runtime_bundle_hash:
                errors.append("measured runtime bundle hash is invalid")

        authorization_hash = binding.get("authorization_event_hash")
        authorization_events = [
            event for event in self.replay()
            if event.event_type == "cal.authorization"
            and event.payload.get("event_hash") == authorization_hash
        ]
        if not authorization_hash or len(authorization_events) != 1:
            errors.append("exactly one matching authorization event is required")
        else:
            auth_event = authorization_events[0]
            auth = dict(auth_event.payload)
            auth_unsigned = {
                key: value for key, value in auth.items()
                if key not in {"event_hash", "signature_b64"}
            }
            if content_hash(auth_unsigned) != authorization_hash:
                errors.append("authorization event's own hash is invalid")
            if not trusted_authority_public_keys:
                errors.append("trusted authorization authority keys are required for run closure")
            else:
                try:
                    from .governance import AuthorizationEvent, verify_authorization_event_signature
                    auth_record = AuthorizationEvent(**auth)
                    if not verify_authorization_event_signature(
                        auth_record, trusted_authority_public_keys
                    ):
                        errors.append("authorization event signature is invalid or untrusted")
                except (TypeError, ValueError, KeyError):
                    errors.append("authorization event signature record is malformed")
            if auth_event.sequence >= (start.sequence if start else 0):
                errors.append("authorization event must precede run start")
            for field, expected in (
                ("task_id", task_id),
                ("operation", binding.get("operation")),
                ("input_hash", input_hash),
                ("manifest_hash", manifest_hash),
            ):
                if auth.get(field) != expected:
                    errors.append(f"authorization {field} does not match run identity")
            if auth.get("authorized") is not True:
                errors.append("run authorization is not an affirmative decision")

        if run_events:
            for event in run_events:
                for field in (
                    "run_id", "task_id", "operation", "input_hash",
                    "manifest_hash", "authorization_event_hash",
                    "artifact_attestation_hash", "artifact_hashes",
                    "runtime_bundle_hash", "runtime_file_hashes",
                    "supervised_bundle_hash", "supervised_entrypoint",
                    "supervised_entrypoint_sha256",
                ):
                    if event.payload.get(field) != binding.get(field):
                        errors.append(f"{event.event_type} has inconsistent {field}")
            if len(core_events) == 5:
                execution = dict(core_events[1].payload)
                verification = dict(core_events[2].payload)
                record = dict(core_events[3].payload)
                terminal = dict(core_events[4].payload)
                if (
                    record.get("task_id") != task_id
                    or record.get("input_hash") != input_hash
                    or record.get("run_id") != run_id
                    or record.get("manifest_hash") != manifest_hash
                    or record.get("artifact_attestation_hash") != artifact_attestation_hash
                    or record.get("artifact_hashes") != artifact_hashes
                    or record.get("runtime_bundle_hash") != binding.get("runtime_bundle_hash")
                    or record.get("runtime_file_hashes") != binding.get("runtime_file_hashes")
                ):
                    errors.append("RunRecord identity does not match run-start identity")
                record_execution = dict(record.get("execution") or {})
                record_verification = dict(record.get("verification") or {})
                if record_execution.get("status") != execution.get("status"):
                    errors.append("RunRecord execution status does not match execution event")
                if record.get("output_hash") != execution.get("output_hash"):
                    errors.append("RunRecord output hash does not match execution event")
                for field in (
                    "supervised_process_receipt_hash", "supervised_bundle_hash",
                    "supervised_entrypoint_sha256",
                ):
                    if record.get(field) != execution.get(field):
                        errors.append(f"RunRecord {field} does not match execution event")
                if record_verification.get("verdict") != verification.get("verdict"):
                    errors.append("RunRecord verdict does not match verification event")
                if terminal.get("verdict") != verification.get("verdict"):
                    errors.append("terminal verdict does not match verification event")
                if execution.get("status") == "FAILED" and verification.get("verdict") != "ABSTAIN":
                    errors.append("failed execution must not close with a verifier PASS or FAIL")
        return RunClosureVerification(
            valid=not errors,
            run_id=run_id,
            task_id=task_id,
            input_hash=input_hash,
            manifest_hash=manifest_hash,
            event_count=len(run_events),
            errors=tuple(errors),
        )

    def verify_supervised_execution(self, run_id: str) -> ProcessClosureVerification:
        """Verify the staged-bundle, process-start and process-completion evidence chain."""
        if not run_id.strip():
            raise ValueError("run_id must not be empty")
        errors: list[str] = []
        integrity = self.verify()
        if not integrity.valid:
            errors.extend(f"ledger integrity: {error}" for error in integrity.errors)
        events = [
            event for event in self.replay()
            if event.payload.get("run_id") == run_id
            and event.event_type in {
                "cal.bundle.staged", "cal.process.started", "cal.process.completed"
            }
        ]
        expected = ["cal.bundle.staged", "cal.process.started", "cal.process.completed"]
        actual = [event.event_type for event in events]
        if actual != expected:
            errors.append(f"process evidence sequence mismatch: expected {expected}, found {actual}")
        task_id = events[0].payload.get("task_id") if events else None
        staged = dict(events[0].payload) if len(events) > 0 else {}
        started = dict(events[1].payload) if len(events) > 1 else {}
        completed = dict(events[2].payload) if len(events) > 2 else {}
        if not task_id:
            errors.append("process evidence is missing task identity")
        for event in events:
            if event.aggregate_id != task_id or event.payload.get("task_id") != task_id:
                errors.append(f"{event.event_type} task identity is inconsistent")
        if len(events) == 3:
            if staged.get("schema_version") != 1:
                errors.append("unsupported or missing execution-bundle schema version")
            files = staged.get("files")
            if not isinstance(files, list) or not files:
                errors.append("staged bundle manifest must contain files")
                files = []
            try:
                calculated = content_hash({
                "schema_version": 1,
                "binding_hash": staged.get("binding_hash"),
                "files": files,
            })
            except (TypeError, ValueError):
                calculated = None
                errors.append("staged bundle manifest is not canonical JSON data")
            bundle_hash = staged.get("bundle_hash")
            if calculated != bundle_hash:
                errors.append("staged bundle manifest hash is invalid")
            if started.get("bundle_hash") != bundle_hash or completed.get("bundle_hash") != bundle_hash:
                errors.append("process evidence bundle hash does not match staged manifest")
            if staged.get("binding_hash") != started.get("artifact_attestation_hash"):
                errors.append("staged bundle is not bound to the artifact attestation")
            entrypoint = started.get("supervised_entrypoint")
            if entrypoint is not None:
                entrypoint_digest = started.get("supervised_entrypoint_sha256")
                file_entries = {item.get("path"): item for item in files if isinstance(item, dict)}
                if entrypoint not in file_entries or file_entries.get(entrypoint, {}).get("sha256") != entrypoint_digest:
                    errors.append("supervised entrypoint digest does not match staged artifact")
            for field in ("executable_sha256", "argv_hash", "process_id"):
                if started.get(field) != completed.get(field):
                    errors.append(f"process completion {field} does not match launch evidence")
            for field in ("executable_sha256", "argv_hash"):
                value = started.get(field)
                if not isinstance(value, str) or len(value) != 64:
                    errors.append(f"process launch {field} is not a SHA-256 digest")
            if not isinstance(started.get("process_id"), int) or started.get("process_id", 0) <= 0:
                errors.append("process launch PID is invalid")
            timed_out = completed.get("timed_out")
            return_code = completed.get("return_code")
            expected_status = "TIMED_OUT" if timed_out else ("SUCCEEDED" if return_code == 0 else "FAILED")
            if completed.get("status") != expected_status:
                errors.append("process status does not match timeout and exit-code evidence")
            for field in ("stdout_sha256", "stderr_sha256"):
                value = completed.get(field)
                if not isinstance(value, str) or len(value) != 64:
                    errors.append(f"{field} is not a SHA-256 digest")
            duration = completed.get("duration_seconds")
            if not isinstance(duration, (int, float)) or duration < 0:
                errors.append("process duration is invalid")
            if completed.get("bundle_verified_after") is not True:
                errors.append("staged bundle failed post-execution verification")
        return ProcessClosureVerification(
            valid=not errors, run_id=run_id, task_id=task_id,
            event_count=len(events), errors=tuple(errors),
        )

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> EvidenceLedger:
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        self.close()
