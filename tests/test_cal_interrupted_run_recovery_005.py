from pathlib import Path

from cal import (
    ArtifactAttestation,
    AuthorizationGrant,
    AuthorizationService,
    CALEngine,
    EvidenceLedger,
    RegistryExecutor,
    TaskSpec,
    Verdict,
    VerificationResult,
    VersionManifest,
)


def _manifest():
    return VersionManifest(
        contract_version="cal-0.19.0",
        task_version="recovery-005",
        model_version="fixture-model-0.1",
        software_version="python-test",
        policy_version="recovery-policy-0.1",
        verifier_version="recovery-verifier-0.1",
    )


def _task():
    return TaskSpec(
        task_id="recovery-task-005",
        operation="fixture_operation",
        inputs={"request": "stable-idempotent-fixture"},
    )


def _authorize(task, manifest):
    service = AuthorizationService({
        "operator": AuthorizationGrant(
            principal_id="operator",
            operations=frozenset({"fixture_operation"}),
            scopes=frozenset({"execute"}),
        )
    })
    return service.require(
        task_id=task.task_id,
        operation=task.operation,
        input_hash=task.input_hash,
        manifest=manifest,
        principal_id="operator",
        action="execute",
        scope="execute",
    )


def _attestation(tmp_path, manifest):
    paths = {}
    for role in ("solver", "verifier", "policy", "configuration"):
        path = tmp_path / f"{role}.txt"
        path.write_text(f"approved {role}\n", encoding="utf-8")
        paths[role] = path
    return ArtifactAttestation.create(manifest, paths)


class _PassVerifier:
    verifier_id = "example.recovery-verifier/0.1"

    def verify(self, task, output):
        return VerificationResult(
            verdict=Verdict.PASS,
            verifier_id=self.verifier_id,
            reason="Recovery fixture passed its independent check.",
            evidence={"accepted": output.get("accepted") is True},
        )


def test_restart_discovers_interrupted_run_and_explicit_retry_is_distinct(tmp_path):
    db = tmp_path / "recovery.sqlite"
    original_run_id = "interrupted-attempt-001"
    task = _task()
    manifest = _manifest()
    calls = []

    # Simulate a process that persisted its start marker and then disappeared.
    with EvidenceLedger(db) as ledger:
        ledger.append(
            event_type="cal.run.started",
            aggregate_id=task.task_id,
            payload={
                "run_id": original_run_id,
                "task_id": task.task_id,
                "operation": task.operation,
                "input_hash": task.input_hash,
                "manifest_hash": manifest.manifest_hash,
            },
        )

    # A new process opens the same durable ledger. Discovery must not dispatch work.
    with EvidenceLedger(db) as recovered_ledger:
        recovered_engine = CALEngine(
            RegistryExecutor({
                "fixture_operation": lambda inputs: calls.append(dict(inputs)) or {"accepted": True}
            }),
            recovered_ledger,
        )
        incomplete = recovered_engine.incomplete_runs()
        assert [item.run_id for item in incomplete] == [original_run_id]
        assert calls == []

        # Retrying is an explicit host decision, with fresh authorization.
        authorization = _authorize(task, manifest)
        attestation = _attestation(tmp_path, manifest)
        record = recovered_engine.run(
            task,
            _PassVerifier(),
            version_manifest=manifest,
            authorization_event=authorization,
            artifact_attestation=attestation,
        )

        assert record.verification.verdict is Verdict.PASS
        assert len(calls) == 1

        events = recovered_ledger.replay()
        starts = [
            event for event in events
            if event.event_type == "cal.run.started"
            and event.payload.get("task_id") == task.task_id
        ]
        assert len(starts) == 2
        retry_run_id = starts[-1].payload["run_id"]
        assert retry_run_id != original_run_id
        assert recovered_ledger.verify_run_closure(retry_run_id).valid

        # The unresolved original attempt is retained, not rewritten as successful.
        remaining = recovered_engine.incomplete_runs()
        assert [item.run_id for item in remaining] == [original_run_id]
        assert not recovered_ledger.verify_run_closure(original_run_id).valid
