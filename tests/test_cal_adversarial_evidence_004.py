from pathlib import Path

import pytest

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
        task_version="adversarial-evidence-004",
        model_version="fixture-model-0.1",
        software_version="python-test",
        policy_version="adversarial-policy-0.1",
        verifier_version="adversarial-verifier-0.1",
    )


def _artifact_set(tmp_path: Path, manifest):
    paths = {}
    for role in ("solver", "verifier", "policy", "configuration"):
        path = tmp_path / f"{role}.txt"
        path.write_text(f"approved {role} bytes\n", encoding="utf-8")
        paths[role] = path
    return paths, ArtifactAttestation.create(manifest, paths)


def _task():
    return TaskSpec(
        task_id="adversarial-evidence-004",
        operation="fixture_operation",
        inputs={"dataset_digest": "approved-dataset-sha256"},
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


class _PassVerifier:
    verifier_id = "example.adversarial-pass-verifier/0.1"

    def verify(self, task, output):
        return VerificationResult(
            verdict=Verdict.PASS,
            verifier_id=self.verifier_id,
            reason="Fixture output meets the deliberately minimal test contract.",
            evidence={"fixture": True},
        )


def test_input_change_after_authorization_is_rejected(tmp_path):
    manifest = _manifest()
    task = _task()
    authorization = _authorize(task, manifest)
    _, attestation = _artifact_set(tmp_path, manifest)

    # Simulate a host mutating the task input after approval was granted.
    task.inputs["dataset_digest"] = "unauthorized-dataset-sha256"

    with EvidenceLedger(tmp_path / "input-tamper.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({"fixture_operation": lambda inputs: {"ok": True}}), ledger)
        with pytest.raises(ValueError, match="authorization event input_hash does not match run"):
            engine.run(
                task,
                _PassVerifier(),
                version_manifest=manifest,
                authorization_event=authorization,
                artifact_attestation=attestation,
            )
        assert ledger.replay() == ()


def test_artifact_change_after_verification_invalidates_attestation(tmp_path):
    manifest = _manifest()
    task = _task()
    authorization = _authorize(task, manifest)
    paths, attestation = _artifact_set(tmp_path, manifest)

    with EvidenceLedger(tmp_path / "artifact-tamper.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({"fixture_operation": lambda inputs: {"ok": True}}), ledger)
        record = engine.run(
            task,
            _PassVerifier(),
            version_manifest=manifest,
            authorization_event=authorization,
            artifact_attestation=attestation,
        )
        assert record.verification.verdict is Verdict.PASS
        assert attestation.verify(manifest).valid

        # The attested source changes only after CAL has accepted the run.
        paths["solver"].write_text("modified after verification\n", encoding="utf-8")
        check = attestation.verify(manifest)
        assert check.valid is False
        assert any("solver artifact content hash mismatch" in item for item in check.errors)


def test_missing_terminal_evidence_is_reported_as_incomplete(tmp_path):
    with EvidenceLedger(tmp_path / "incomplete.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({}), ledger)
        ledger.append(
            event_type="cal.run.started",
            aggregate_id="interrupted-task",
            payload={
                "run_id": "interrupted-run",
                "task_id": "interrupted-task",
                "input_hash": "input-hash",
                "manifest_hash": "manifest-hash",
            },
        )

        incomplete = engine.incomplete_runs()
        assert len(incomplete) == 1
        assert incomplete[0].run_id == "interrupted-run"

        closure = ledger.verify_run_closure("interrupted-run")
        assert closure.valid is False
        assert any("run event sequence mismatch" in item for item in closure.errors)
