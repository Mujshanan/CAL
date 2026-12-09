from __future__ import annotations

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
from examples.cal_idempotency_006.host_adapter import IdempotentExternalStore


class SimulatedProcessCrash(BaseException):
    """Crash after the external system commits but before CAL records completion."""


class _PassVerifier:
    verifier_id = "example.idempotency-verifier/0.1"

    def verify(self, task, output):
        accepted = output.get("status") == "APPLIED"
        return VerificationResult(
            verdict=Verdict.PASS if accepted else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason="External operation receipt was checked.",
            evidence={"external_receipt_present": accepted},
        )


def _manifest():
    return VersionManifest(
        contract_version="cal-0.19.0",
        task_version="idempotency-006",
        model_version="host-adapter-fixture-0.1",
        software_version="python-test",
        policy_version="idempotency-policy-0.1",
        verifier_version="idempotency-verifier-0.1",
    )


def _task(idempotency_key="report:publish:revision-7", request=None):
    return TaskSpec(
        task_id="idempotency-task-006",
        operation="publish_report",
        inputs={
            "idempotency_key": idempotency_key,
            "request": request or {"report_id": "report-42", "revision": 7},
        },
    )


def _authorize(task, manifest):
    service = AuthorizationService({
        "operator": AuthorizationGrant(
            principal_id="operator",
            operations=frozenset({"publish_report"}),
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


def test_retry_after_external_commit_does_not_duplicate_effect(tmp_path):
    ledger_path = tmp_path / "cal.sqlite"
    external_path = tmp_path / "external.sqlite"
    external = IdempotentExternalStore(external_path)
    task = _task()
    manifest = _manifest()
    attestation = _attestation(tmp_path, manifest)
    verifier = _PassVerifier()

    # Attempt 1: external commit succeeds, then process termination occurs
    # before the handler returns and before CAL can record execution completion.
    def crash_after_external_commit(inputs):
        external.apply_once(inputs["idempotency_key"], inputs["request"])
        raise SimulatedProcessCrash("simulated process termination")

    with EvidenceLedger(ledger_path) as ledger:
        engine = CALEngine(
            RegistryExecutor({"publish_report": crash_after_external_commit}), ledger
        )
        with pytest.raises(SimulatedProcessCrash):
            engine.run(
                task,
                verifier,
                version_manifest=manifest,
                authorization_event=_authorize(task, manifest),
                artifact_attestation=attestation,
            )
        original_incomplete = engine.incomplete_runs()
        assert len(original_incomplete) == 1
        original_run_id = original_incomplete[0].run_id
        assert external.operation_count() == 1
        assert ledger.verify().valid

    # Attempt 2: after restart, retry with the SAME key. The external adapter
    # returns its original receipt without applying the effect a second time.
    with EvidenceLedger(ledger_path) as recovered_ledger:
        retry_engine = CALEngine(
            RegistryExecutor({
                "publish_report": lambda inputs: external.apply_once(
                    inputs["idempotency_key"], inputs["request"]
                )
            }),
            recovered_ledger,
        )
        assert [item.run_id for item in retry_engine.incomplete_runs()] == [original_run_id]
        record = retry_engine.run(
            task,
            verifier,
            version_manifest=manifest,
            authorization_event=_authorize(task, manifest),
            artifact_attestation=attestation,
        )

        assert record.execution.status.value == "SUCCEEDED"
        assert record.verification.verdict is Verdict.PASS
        assert external.operation_count() == 1
        assert external.lookup(task.inputs["idempotency_key"]) == record.execution.output

        starts = [
            event for event in recovered_ledger.replay()
            if event.event_type == "cal.run.started"
            and event.payload.get("task_id") == task.task_id
        ]
        assert len(starts) == 2
        retry_run_id = starts[-1].payload["run_id"]
        assert retry_run_id != original_run_id
        assert recovered_ledger.verify_run_closure(retry_run_id).valid
        task_events = recovered_ledger.replay(aggregate_id=task.task_id)
        for event_type in ("cal.artifact.attested", "cal.authorization"):
            matching = [event for event in task_events if event.event_type == event_type]
            assert len(matching) == 1
        runtime_events = [
            event for event in task_events if event.event_type == "cal.runtime.measured"
        ]
        assert len(runtime_events) == 2
        assert [item.run_id for item in retry_engine.incomplete_runs()] == [original_run_id]


def test_idempotency_key_cannot_be_reused_for_different_payload(tmp_path):
    external = IdempotentExternalStore(tmp_path / "external.sqlite")
    external.apply_once("operation-key-1", {"amount": 10})
    with pytest.raises(ValueError, match="different request payload"):
        external.apply_once("operation-key-1", {"amount": 1000})
    assert external.operation_count() == 1


def test_distinct_idempotency_keys_represent_distinct_operations(tmp_path):
    external = IdempotentExternalStore(tmp_path / "external.sqlite")
    external.apply_once("operation-key-1", {"report_id": "A"})
    external.apply_once("operation-key-2", {"report_id": "A"})
    assert external.operation_count() == 2
