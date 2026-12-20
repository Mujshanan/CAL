from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cal import (
    ArtifactAttestation, AuthorizationGrant, AuthorizationService, CALEngine, EvidenceLedger,
    ExecutionStatus, RegistryExecutor, TaskSpec, Verdict, VerificationResult,
    VersionManifest,
)


AUTHORITY_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
AUTHORITY_ID = "test-cal-authority"
AUTHORITY_PUBLIC_KEYS = {
    AUTHORITY_ID: AUTHORITY_KEY.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
}


class PassingVerifier:
    verifier_id = "test.verifier"

    def verify(self, task, output):
        return VerificationResult(
            verdict=Verdict.PASS, verifier_id=self.verifier_id,
            reason="test proof", evidence={"output": output},
        )


class RaisingVerifier:
    verifier_id = "raising.verifier"

    def verify(self, task, output):
        raise RuntimeError("verifier unavailable")


def manifest():
    return VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")



def artifact_attestation(tmp_path, version=None):
    version = version or manifest()
    files = {}
    for role in ("solver", "verifier", "policy", "configuration"):
        path = tmp_path / f"{role}.artifact"
        path.write_bytes(f"{role}-artifact-v1".encode())
        files[role] = path
    return ArtifactAttestation.create(version, files)


def authorization(task):
    service = AuthorizationService({
        "engineer-1": AuthorizationGrant(
            principal_id="engineer-1",
            operations=frozenset({task.operation}),
            scopes=frozenset({"execute"}),
        )
    }, authority_id=AUTHORITY_ID, signing_key=AUTHORITY_KEY, trusted_public_keys=AUTHORITY_PUBLIC_KEYS)
    return service.authorize(
        task_id=task.task_id, operation=task.operation, input_hash=task.input_hash,
        manifest=manifest(), principal_id="engineer-1", action="execute", scope="execute",
    )



def test_ledger_engine_rejects_unsigned_authorization_before_adapter_dispatch(tmp_path):
    from dataclasses import replace
    import pytest

    called = []
    with EvidenceLedger(tmp_path / "unsigned.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: called.append(True) or {"ok": True}}),
            ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("unsigned-task", "solve")
        unsigned = replace(authorization(task), signature_b64="")
        with pytest.raises(PermissionError, match="trusted authority signature"):
            engine.run(
                task, PassingVerifier(), version_manifest=manifest(),
                authorization_event=unsigned,
                artifact_attestation=artifact_attestation(tmp_path),
            )
        assert called == []
        assert ledger.replay() == ()


def test_tampered_authorization_signature_is_rejected_before_dispatch(tmp_path):
    from dataclasses import replace
    import base64
    import pytest

    called = []
    with EvidenceLedger(tmp_path / "tampered-signature.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: called.append(True) or {"ok": True}}),
            ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("tampered-signature-task", "solve")
        tampered = replace(
            authorization(task),
            signature_b64=base64.b64encode(bytes(64)).decode("ascii"),
        )
        with pytest.raises(PermissionError, match="trusted authority signature"):
            engine.run(
                task, PassingVerifier(), version_manifest=manifest(),
                authorization_event=tampered,
                artifact_attestation=artifact_attestation(tmp_path),
            )
        assert called == []
        assert ledger.replay() == ()


def test_untrusted_authority_signature_is_rejected_before_dispatch(tmp_path):
    import pytest
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    other_key = Ed25519PrivateKey.from_private_bytes(bytes(range(33, 65)))
    other_public = other_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    called = []
    with EvidenceLedger(tmp_path / "untrusted-authority.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: called.append(True) or {"ok": True}}),
            ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("untrusted-authority-task", "solve")
        other_service = AuthorizationService({
            "engineer-1": AuthorizationGrant(
                "engineer-1", frozenset({"solve"}), frozenset({"execute"})
            )
        }, authority_id="untrusted-authority", signing_key=other_key,
           trusted_public_keys={"untrusted-authority": other_public})
        event = other_service.authorize(
            task_id=task.task_id, operation=task.operation, input_hash=task.input_hash,
            manifest=manifest(), principal_id="engineer-1", action="execute", scope="execute",
        )
        with pytest.raises(PermissionError, match="trusted authority signature"):
            engine.run(
                task, PassingVerifier(), version_manifest=manifest(),
                authorization_event=event,
                artifact_attestation=artifact_attestation(tmp_path),
            )
        assert called == []
        assert ledger.replay() == ()


def test_ledger_rejects_replayed_authorization_event(tmp_path):
    import pytest

    task = TaskSpec("replayed-auth-task", "solve")
    event = authorization(task)
    with EvidenceLedger(tmp_path / "replayed-auth.sqlite") as ledger:
        first = ledger.append_authorization_event(
            event, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS
        )
        assert first.payload["event_hash"] == event.event_hash
        with pytest.raises(PermissionError, match="authorization event replay is rejected"):
            ledger.append_authorization_event(
                event, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS
            )


def test_engine_without_ledger_preserves_existing_behavior():
    engine = CALEngine(RegistryExecutor({"solve": lambda inputs: {"y": inputs["x"] + 1}}))
    record = engine.run(TaskSpec("t-1", "solve", {"x": 2}), PassingVerifier())
    assert record.execution.status is ExecutionStatus.SUCCEEDED
    assert record.verification.verdict is Verdict.PASS


def test_success_persists_bound_start_execution_verification_and_terminal(tmp_path):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda inputs: {"y": inputs["x"] + 1}}), ledger,
            trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("t-1", "solve", {"x": 2})
        record = engine.run(
            task, PassingVerifier(), version_manifest=manifest(),
            authorization_event=authorization(task),
            artifact_attestation=artifact_attestation(tmp_path),
        )
        events = ledger.replay(aggregate_id="t-1")
        assert [e.event_type for e in events] == [
            "cal.artifact.attested", "cal.authorization", "cal.runtime.measured",
            "cal.run.started", "cal.execution.completed",
            "cal.verification.completed", "cal.run_record", "cal.run.completed",
        ]
        assert all(e.payload["input_hash"] == record.input_hash for e in events[3:])
        assert all(
            e.payload["manifest_hash"] == manifest().manifest_hash
            for e in events if e.event_type != "cal.runtime.measured"
        )
        assert events[0].payload["artifact_hashes"].keys() == {"solver", "verifier", "policy", "configuration"}
        assert ledger.verify().valid
        assert engine.incomplete_runs() == ()
        assert events[2].payload["file_hashes"].keys() == {"executor", "handler", "verifier"}
        closure = ledger.verify_run_closure(events[3].payload["run_id"], trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        assert closure.valid, closure.errors
        assert closure.task_id == "t-1"
        assert closure.input_hash == record.input_hash
        assert closure.manifest_hash == manifest().manifest_hash
        wrong_key = Ed25519PrivateKey.from_private_bytes(bytes(range(33, 65)))
        wrong_public = wrong_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        rejected_closure = ledger.verify_run_closure(
            events[3].payload["run_id"],
            trusted_authority_public_keys={"wrong-authority": wrong_public},
        )
        assert not rejected_closure.valid
        assert any("signature is invalid or untrusted" in error for error in rejected_closure.errors)


def test_execution_failure_is_recorded_and_verification_abstains(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        task = TaskSpec("t-2", "missing")
        record = engine.run(task, PassingVerifier(), version_manifest=manifest(),
                            authorization_event=authorization(task),
                            artifact_attestation=artifact_attestation(tmp_path))
        assert record.verification.verdict is Verdict.ABSTAIN
        assert [e.event_type for e in ledger.replay()] == [
            "cal.artifact.attested", "cal.authorization", "cal.runtime.measured",
            "cal.run.started", "cal.execution.completed", "cal.verification.completed", "cal.run_record",
            "cal.run.completed",
        ]


def test_verifier_exception_is_persisted_as_abstain(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({"solve": lambda _: {"ok": True}}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        task = TaskSpec("t-3", "solve")
        record = engine.run(task, RaisingVerifier(), version_manifest=manifest(),
                            authorization_event=authorization(task),
                       artifact_attestation=artifact_attestation(tmp_path))
        assert record.verification.verdict is Verdict.ABSTAIN
        assert ledger.replay()[-1].event_type == "cal.run.completed"


def test_start_append_failure_prevents_dispatch(tmp_path, monkeypatch):
    called = []
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        original = ledger.append
        def fail_start(**kwargs):
            if kwargs["event_type"] == "cal.run.started":
                raise OSError("disk unavailable")
            return original(**kwargs)
        monkeypatch.setattr(ledger, "append", fail_start)
        engine = CALEngine(RegistryExecutor({"solve": lambda _: called.append(True) or {}}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        task = TaskSpec("t-4", "solve")
        import pytest
        with pytest.raises(OSError):
            engine.run(task, None, version_manifest=manifest(),
                       authorization_event=authorization(task),
                       artifact_attestation=artifact_attestation(tmp_path))
    assert called == []


def test_terminal_append_failure_leaves_detectable_incomplete_run(tmp_path, monkeypatch):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        original = ledger.append
        def fail_terminal(**kwargs):
            if kwargs["event_type"] == "cal.run.completed":
                raise OSError("disk unavailable")
            return original(**kwargs)
        monkeypatch.setattr(ledger, "append", fail_terminal)
        engine = CALEngine(RegistryExecutor({"solve": lambda _: {"ok": True}}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        import pytest
        with pytest.raises(OSError):
            task = TaskSpec("t-5", "solve")
            engine.run(task, PassingVerifier(), version_manifest=manifest(),
                       authorization_event=authorization(task),
                       artifact_attestation=artifact_attestation(tmp_path))
        monkeypatch.setattr(ledger, "append", original)
        assert len(engine.incomplete_runs()) == 1
        assert engine.incomplete_runs()[0].task_id == "t-5"


def test_incomplete_run_survives_restart_and_is_not_relabelled_solver_failure(tmp_path, monkeypatch):
    path = tmp_path / "evidence.sqlite"
    with EvidenceLedger(path) as ledger:
        original = ledger.append
        def fail_after_start(**kwargs):
            if kwargs["event_type"] == "cal.execution.completed":
                raise OSError("write interrupted")
            return original(**kwargs)
        monkeypatch.setattr(ledger, "append", fail_after_start)
        engine = CALEngine(RegistryExecutor({"solve": lambda _: {"ok": True}}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        import pytest
        with pytest.raises(OSError):
            task = TaskSpec("t-6", "solve")
            engine.run(task, None, version_manifest=manifest(),
                       authorization_event=authorization(task),
                       artifact_attestation=artifact_attestation(tmp_path))
    with EvidenceLedger(path) as reopened:
        recovered = CALEngine(RegistryExecutor({}), reopened).incomplete_runs()
        assert len(recovered) == 1
        assert recovered[0].task_id == "t-6"


def test_ledger_backed_run_rejects_missing_or_mismatched_authorization(tmp_path):
    called = []
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({"solve": lambda _: called.append(True) or {}}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        task = TaskSpec("t-7", "solve")
        import pytest
        with pytest.raises(ValueError, match="artifact_attestation"):
            engine.run(task, PassingVerifier(), version_manifest=manifest(),
                       authorization_event=authorization(task))
        wrong_task = TaskSpec("different-task", "solve")
        with pytest.raises(ValueError, match="task_id"):
            engine.run(task, PassingVerifier(), version_manifest=manifest(),
                       authorization_event=authorization(wrong_task),
                       artifact_attestation=artifact_attestation(tmp_path))
    assert called == []


def test_run_closure_rejects_unbound_manifest_or_missing_authorization(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        ledger.append(
            event_type="cal.run.started", aggregate_id="t-8",
            payload={
                "run_id": "run-unclosed", "task_id": "t-8", "operation": "solve",
                "input_hash": "a" * 64, "manifest_hash": None,
                "authorization_event_hash": None,
            },
        )
        closure = ledger.verify_run_closure("run-unclosed", trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        assert not closure.valid
        assert any("version-manifest" in error for error in closure.errors)
        assert any("authorization event" in error for error in closure.errors)


def test_artifact_tampering_is_rejected_before_adapter_dispatch(tmp_path):
    import pytest
    called = []
    version = manifest()
    attestation = artifact_attestation(tmp_path, version)
    (tmp_path / "solver.artifact").write_bytes(b"changed solver bytes")
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: called.append(True) or {"ok": True}}),
            ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("t-9", "solve")
        with pytest.raises(ValueError, match="artifact attestation rejected"):
            engine.run(
                task, PassingVerifier(), version_manifest=version,
                authorization_event=authorization(task),
                artifact_attestation=attestation,
            )
    assert called == []


def test_artifact_attestation_requires_all_four_roles(tmp_path):
    import pytest
    version = manifest()
    solver = tmp_path / "solver"
    solver.write_bytes(b"solver")
    with pytest.raises(ValueError, match="artifact roles mismatch"):
        ArtifactAttestation.create(version, {"solver": solver})


def test_artifact_changed_after_admission_is_rejected_at_dispatch(tmp_path, monkeypatch):
    import pytest
    called = []
    version = manifest()
    attestation = artifact_attestation(tmp_path, version)
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        original = ledger.append
        def mutate_after_start(**kwargs):
            result = original(**kwargs)
            if kwargs["event_type"] == "cal.run.started":
                (tmp_path / "solver.artifact").write_bytes(b"mutated after admission")
            return result
        monkeypatch.setattr(ledger, "append", mutate_after_start)
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: called.append(True) or {"ok": True}}),
            ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("t-10", "solve")
        with pytest.raises(ValueError, match="changed before dispatch"):
            engine.run(
                task, PassingVerifier(), version_manifest=version,
                authorization_event=authorization(task),
                artifact_attestation=attestation,
            )
        assert ledger.replay()[-1].event_type == "cal.run.aborted"
        assert engine.incomplete_runs() == ()
    assert called == []



def test_runtime_handler_substitution_is_rejected_before_dispatch(tmp_path, monkeypatch):
    import pytest
    called = []
    executor = RegistryExecutor({"solve": lambda _: {"source": "approved"}})
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        original_append = ledger.append
        def substitute_after_start(**kwargs):
            result = original_append(**kwargs)
            if kwargs["event_type"] == "cal.run.started":
                executor.handlers["solve"] = lambda _: called.append(True) or {"source": "substituted"}
            return result
        monkeypatch.setattr(ledger, "append", substitute_after_start)
        engine = CALEngine(executor, ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        task = TaskSpec("t-11", "solve")
        with pytest.raises(ValueError, match="measured runtime identity changed"):
            engine.run(
                task, PassingVerifier(), version_manifest=manifest(),
                authorization_event=authorization(task),
                artifact_attestation=artifact_attestation(tmp_path),
            )
        assert ledger.replay()[-1].event_type == "cal.run.aborted"
        assert engine.incomplete_runs() == ()
    assert called == []


def test_runtime_measurement_binds_python_process_and_artifact_set(tmp_path):
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: {"ok": True}}), ledger,
            trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        task = TaskSpec("t-12", "solve")
        engine.run(
            task, PassingVerifier(), version_manifest=manifest(),
            authorization_event=authorization(task),
            artifact_attestation=artifact_attestation(tmp_path),
        )
        runtime_event = next(
            event for event in ledger.replay()
            if event.event_type == "cal.runtime.measured"
        )
        assert runtime_event.payload["artifact_attestation_hash"]
        assert runtime_event.payload["runtime_facts"]["python_executable_sha256"]
        assert runtime_event.payload["runtime_facts"]["process_id"] > 0
        assert "path" not in runtime_event.payload["files"][0]
