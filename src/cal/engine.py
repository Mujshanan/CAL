"""Verification-first CAL execution with optional durable evidence integration."""
from __future__ import annotations

import collections.abc
import json
import uuid
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Protocol

from .attestation import ArtifactAttestation
from .contracts import (
    ExecutionResult, ExecutionStatus, RunRecord, TaskSpec, Verdict,
    VerificationResult, content_hash,
)
from .ledger import EvidenceLedger
from .governance import verify_authorization_event_signature
from .runtime import RuntimeAttestation
from .supervisor import ExecutionBundle, SupervisedProcessRunner


Handler = collections.abc.Callable[
    [collections.abc.Mapping[str, Any]], collections.abc.Mapping[str, Any]
]


class Verifier(Protocol):
    verifier_id: str

    def verify(
        self, task: TaskSpec, output: collections.abc.Mapping[str, Any]
    ) -> VerificationResult: ...


@dataclass(slots=True)
class RegistryExecutor:
    """Executes only explicitly registered operations; never evaluates user code."""
    handlers: dict[str, Handler]

    def execute(self, task: TaskSpec) -> ExecutionResult:
        handler = self.handlers.get(task.operation)
        if handler is None:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                error_code="OPERATION_NOT_REGISTERED",
                error_message=f"No handler registered for operation '{task.operation}'",
            )
        try:
            output = handler(task.inputs)
            if not isinstance(output, collections.abc.Mapping):
                raise TypeError("operation handler must return a mapping")
            content_hash(dict(output))
            detached = json.loads(json.dumps(dict(output), allow_nan=False))
            return ExecutionResult(status=ExecutionStatus.SUCCEEDED, output=detached)
        except Exception as exc:  # noqa: BLE001 - isolate registered adapter failures
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                error_code="OPERATION_FAILED",
                error_message=f"{type(exc).__name__}: {exc}",
            )


@dataclass(frozen=True, slots=True)
class IncompleteRun:
    run_id: str
    task_id: str
    input_hash: str
    manifest_hash: str | None
    started_sequence: int


class CALEngine:
    """Run CAL tasks; when configured, commit a start marker before invoking adapters.

    A ledger write failure is surfaced to the caller. In particular, failure to append
    the start marker prevents dispatch; failure after dispatch leaves a detectable open
    attempt rather than falsely claiming durable completion.
    """

    def __init__(
        self, executor: RegistryExecutor, ledger: EvidenceLedger | None = None,
        *, supervised_runner: SupervisedProcessRunner | None = None,
        trusted_authority_public_keys: collections.abc.Mapping[str, bytes] | None = None,
    ):
        self._executor = executor
        self._ledger = ledger
        self._supervised_runner = supervised_runner
        self._trusted_authority_public_keys = dict(trusted_authority_public_keys or {})

    def run(
        self, task: TaskSpec, verifier: Verifier | None, *,
        version_manifest: Any | None = None,
        authorization_event: Any | None = None,
        artifact_attestation: ArtifactAttestation | None = None,
        supervised_command: tuple[str, ...] | list[str] | None = None,
        supervised_bundle_root: str | Path | None = None,
        supervised_entrypoint: str = "solver",
        supervised_timeout_seconds: float = 60.0,
    ) -> RunRecord:
        run_id = str(uuid.uuid4())
        manifest_hash = (
            getattr(version_manifest, "manifest_hash", None)
            if version_manifest is not None else None
        )
        authorization_hash = None
        artifact_attestation_hash = None
        artifact_hashes: dict[str, str] = {}
        runtime_attestation = None
        if self._ledger is not None:
            if version_manifest is None or not manifest_hash:
                raise ValueError("ledger-backed runs require an exact version_manifest")
            if artifact_attestation is None:
                raise ValueError("ledger-backed runs require an artifact_attestation")
            artifact_check = artifact_attestation.verify(version_manifest)
            if not artifact_check.valid:
                raise ValueError("artifact attestation rejected: " + "; ".join(artifact_check.errors))
            artifact_attestation_hash = artifact_attestation.attestation_hash
            artifact_hashes = artifact_attestation.artifact_hashes
            if authorization_event is None:
                raise ValueError("ledger-backed runs require a successful authorization_event")
            if not authorization_event.authorized:
                raise PermissionError("authorization event is denied")
            expected_auth = {
                "task_id": task.task_id,
                "operation": task.operation,
                "input_hash": task.input_hash,
                "manifest_hash": manifest_hash,
            }
            for field, expected in expected_auth.items():
                if getattr(authorization_event, field, None) != expected:
                    raise ValueError(f"authorization event {field} does not match run")
            auth_payload = {
                field: getattr(authorization_event, field)
                for field in (
                    "sequence", "task_id", "operation", "input_hash",
                    "manifest_hash", "principal_id", "action", "scope",
                    "authorized", "reason", "previous_event_hash", "authority_id", "event_hash",
                )
            }
            auth_unsigned = {key: value for key, value in auth_payload.items() if key != "event_hash"}
            if content_hash(auth_unsigned) != authorization_event.event_hash:
                raise ValueError("authorization event hash is invalid")
            if not verify_authorization_event_signature(
                authorization_event, self._trusted_authority_public_keys
            ):
                raise PermissionError("authorization event lacks a trusted authority signature")
            runtime_attestation = RuntimeAttestation.capture(
                artifact_attestation_hash=artifact_attestation_hash,
                executor=self._executor,
                operation=task.operation,
                verifier=verifier,
            )
            self._ledger.append_artifact_attestation(
                task_id=task.task_id,
                attestation=artifact_attestation,
            )
            self._ledger.append_authorization_event(
                authorization_event,
                trusted_authority_public_keys=self._trusted_authority_public_keys,
            )
            authorization_hash = authorization_event.event_hash
            self._ledger.append_runtime_attestation(
                task_id=task.task_id,
                runtime_attestation=runtime_attestation,
            )
        supervised_bundle = None
        process_receipt = None
        process_receipt_hash = None
        entrypoint_sha256 = None
        if supervised_command is not None:
            if self._ledger is None or artifact_attestation is None or version_manifest is None:
                raise ValueError("supervised execution requires ledger-backed artifact-attested execution")
            if supervised_bundle_root is None:
                raise ValueError("supervised execution requires an explicit bundle staging root")
            if not isinstance(supervised_entrypoint, str) or not supervised_entrypoint:
                raise ValueError("supervised_entrypoint must be a non-empty artifact role")
            if supervised_entrypoint not in {item.role for item in artifact_attestation.artifacts}:
                raise ValueError("supervised entrypoint must name an attested artifact role")
            command = tuple(supervised_command)
            if not command or command[-1] != supervised_entrypoint:
                raise ValueError("supervised command must end with the exact staged entrypoint role")
            source_check = artifact_attestation.verify(version_manifest)
            if not source_check.valid:
                raise ValueError("artifact attestation rejected before staging: " + "; ".join(source_check.errors))
            bundle_files = {item.role: Path(item.path).read_bytes() for item in artifact_attestation.artifacts}
            supervised_bundle = ExecutionBundle.stage(
                bundle_files, supervised_bundle_root,
                binding_hash=artifact_attestation_hash,
            )
            bundle_errors = list(supervised_bundle.verify())
            staged_by_role = {item.path: item for item in supervised_bundle.files}
            for artifact in artifact_attestation.artifacts:
                staged = staged_by_role.get(artifact.role)
                if staged is None or staged.sha256 != artifact.sha256 or staged.size_bytes != artifact.size_bytes:
                    bundle_errors.append(f"{artifact.role} staged bytes do not match the artifact attestation")
            source_recheck = artifact_attestation.verify(version_manifest)
            if bundle_errors or not source_recheck.valid:
                raise ValueError("supervised bundle admission failed: " + "; ".join((*bundle_errors, *source_recheck.errors)))
            entrypoint_file = next(item for item in supervised_bundle.files if item.path == supervised_entrypoint)
            entrypoint_sha256 = entrypoint_file.sha256
        binding = {
            "run_id": run_id,
            "task_id": task.task_id,
            "operation": task.operation,
            "input_hash": task.input_hash,
            "manifest_hash": manifest_hash,
            "authorization_event_hash": authorization_hash,
            "artifact_attestation_hash": artifact_attestation_hash,
            "artifact_hashes": artifact_hashes,
            "runtime_bundle_hash": (
                runtime_attestation.bundle_hash if runtime_attestation is not None else None
            ),
            "runtime_file_hashes": (
                runtime_attestation.file_hashes if runtime_attestation is not None else {}
            ),
            "supervised_bundle_hash": supervised_bundle.bundle_hash if supervised_bundle is not None else None,
            "supervised_entrypoint": supervised_entrypoint if supervised_bundle is not None else None,
            "supervised_entrypoint_sha256": entrypoint_sha256,
        }
        if self._ledger is not None:
            self._ledger.append(
                event_type="cal.run.started",
                aggregate_id=task.task_id,
                payload=binding,
            )

        if self._ledger is not None and artifact_attestation is not None:
            dispatch_check = artifact_attestation.verify(version_manifest)
            if not dispatch_check.valid:
                self._ledger.append(
                    event_type="cal.run.aborted",
                    aggregate_id=task.task_id,
                    payload={
                        **binding,
                        "reason": "artifact revalidation failed immediately before dispatch",
                        "errors": list(dispatch_check.errors),
                    },
                )
                raise ValueError(
                    "artifact attestation changed before dispatch: "
                    + "; ".join(dispatch_check.errors)
                )

        if self._ledger is not None and runtime_attestation is not None:
            runtime_check = runtime_attestation.verify(
                artifact_attestation_hash=artifact_attestation_hash,
                executor=self._executor,
                operation=task.operation,
                verifier=verifier,
            )
            if not runtime_check.valid:
                self._ledger.append(
                    event_type="cal.run.aborted",
                    aggregate_id=task.task_id,
                    payload={
                        **binding,
                        "reason": "measured runtime identity changed before dispatch",
                        "errors": list(runtime_check.errors),
                    },
                )
                raise ValueError(
                    "measured runtime identity changed before dispatch: "
                    + "; ".join(runtime_check.errors)
                )

        if supervised_bundle is not None:
            runner = self._supervised_runner or SupervisedProcessRunner(ledger=self._ledger)
            if runner.ledger is not self._ledger:
                raise ValueError("supervised runner must write to the CALEngine evidence ledger")
            evidence_context = {
                key: value for key, value in binding.items()
                if key not in {"run_id", "task_id"}
            }
            process_receipt = runner.run(
                supervised_bundle, supervised_command,
                task_id=task.task_id, run_id=run_id,
                timeout_seconds=supervised_timeout_seconds,
                evidence_context=evidence_context,
            )
            process_receipt_hash = content_hash(process_receipt.to_payload())
            if process_receipt.status != "SUCCEEDED" or not process_receipt.bundle_verified_after:
                execution = ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    error_code="SUPERVISED_PROCESS_FAILED",
                    error_message=f"supervised process status={process_receipt.status}; bundle_verified_after={process_receipt.bundle_verified_after}",
                )
            elif process_receipt.stdout_truncated:
                execution = ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    error_code="SUPERVISED_OUTPUT_TRUNCATED",
                    error_message="supervised process output exceeded the retained output limit",
                )
            else:
                try:
                    decoded = json.loads(process_receipt.stdout)
                    if not isinstance(decoded, dict):
                        raise TypeError("supervised JSON output must be an object")
                    content_hash(decoded)
                    detached = json.loads(json.dumps(decoded, allow_nan=False))
                    execution = ExecutionResult(status=ExecutionStatus.SUCCEEDED, output=detached)
                except (ValueError, TypeError, json.JSONDecodeError) as exc:
                    execution = ExecutionResult(
                        status=ExecutionStatus.FAILED,
                        error_code="SUPERVISED_OUTPUT_INVALID",
                        error_message=f"{type(exc).__name__}: {exc}",
                    )
        else:
            execution = self._executor.execute(task)
        if self._ledger is not None:
            self._ledger.append(
                event_type="cal.execution.completed",
                aggregate_id=task.task_id,
                payload={
                    **binding,
                    "status": execution.status.value,
                    "error_code": execution.error_code,
                    "output_hash": (
                        content_hash(dict(execution.output))
                        if execution.output is not None else None
                    ),
                    "supervised_process_receipt_hash": process_receipt_hash,
                },
            )

        if execution.status is not ExecutionStatus.SUCCEEDED:
            verification = VerificationResult(
                verdict=Verdict.ABSTAIN,
                verifier_id="cal.kernel",
                reason="Execution did not succeed; no verification was attempted.",
                evidence={
                    "execution_status": execution.status.value,
                    "error_code": execution.error_code or "UNKNOWN",
                },
            )
            output_hash = None
        else:
            output = execution.output or {}
            output_hash = content_hash(dict(output))
            if verifier is None:
                verification = VerificationResult(
                    verdict=Verdict.ABSTAIN,
                    verifier_id="cal.kernel",
                    reason="No independent verifier was supplied; execution success is not verification.",
                    evidence={"output_hash": output_hash},
                )
            else:
                try:
                    verification = verifier.verify(task, output)
                    if not isinstance(verification, VerificationResult):
                        raise TypeError("verifier must return VerificationResult")
                except Exception as exc:  # noqa: BLE001 - verifier boundary fails closed
                    verification = VerificationResult(
                        verdict=Verdict.ABSTAIN,
                        verifier_id=getattr(verifier, "verifier_id", "unknown.verifier"),
                        reason=f"Verifier error: {type(exc).__name__}: {exc}",
                        evidence={"output_hash": output_hash},
                    )

        record = RunRecord(task.task_id, task.input_hash, execution, verification, output_hash)
        if self._ledger is not None:
            self._ledger.append(
                event_type="cal.verification.completed",
                aggregate_id=task.task_id,
                payload={
                    **binding,
                    "verdict": verification.verdict.value,
                    "verifier_id": verification.verifier_id,
                    "reason": verification.reason,
                    "evidence": dict(verification.evidence),
                },
            )
            self._ledger.append_run_record(
                record, run_id=run_id, manifest_hash=manifest_hash,
                operation=task.operation,
                authorization_event_hash=authorization_hash,
                artifact_attestation_hash=artifact_attestation_hash,
                artifact_hashes=artifact_hashes,
                runtime_bundle_hash=binding["runtime_bundle_hash"],
                runtime_file_hashes=binding["runtime_file_hashes"],
                supervised_process_receipt_hash=process_receipt_hash,
                supervised_bundle_hash=binding["supervised_bundle_hash"],
                supervised_entrypoint=binding["supervised_entrypoint"],
                supervised_entrypoint_sha256=entrypoint_sha256,
            )
            self._ledger.append(
                event_type="cal.run.completed",
                aggregate_id=task.task_id,
                payload={**binding, "verdict": verification.verdict.value},
            )
        return record

    def incomplete_runs(self) -> tuple[IncompleteRun, ...]:
        """Find started runs lacking a terminal completion event."""
        if self._ledger is None:
            return ()
        started: dict[str, tuple[dict[str, Any], int]] = {}
        completed: set[str] = set()
        for event in self._ledger.replay():
            payload = dict(event.payload)
            run_id = payload.get("run_id")
            if not isinstance(run_id, str):
                continue
            if event.event_type == "cal.run.started":
                started[run_id] = (payload, event.sequence)
            elif event.event_type in {"cal.run.completed", "cal.run.aborted"}:
                completed.add(run_id)
        return tuple(
            IncompleteRun(
                run_id=run_id,
                task_id=payload["task_id"],
                input_hash=payload["input_hash"],
                manifest_hash=payload.get("manifest_hash"),
                started_sequence=sequence,
            )
            for run_id, (payload, sequence) in started.items()
            if run_id not in completed
        )
