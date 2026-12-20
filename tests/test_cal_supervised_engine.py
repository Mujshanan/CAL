import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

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


AUTHORITY_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
AUTHORITY_PUBLIC_KEYS = {
    "test-supervised-authority": AUTHORITY_KEY.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
}


class OutputVerifier:
    verifier_id = "test.supervised-json"

    def verify(self, task, output):
        return VerificationResult(
            verdict=Verdict.PASS if output.get("value") == 42 else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason="Checked decoded child output against the expected value.",
            evidence={"observed": output.get("value")},
        )


def _governed_inputs(tmp_path, task):
    manifest = VersionManifest("c1", "t1", "m1", "s1", "p1", "v1")
    artifact_paths = {
        "solver": tmp_path / "solver.py",
        "verifier": tmp_path / "verifier.py",
        "policy": tmp_path / "policy.json",
        "configuration": tmp_path / "configuration.json",
    }
    artifact_paths["solver"].write_text(
        "import json\nprint(json.dumps({'value': 42}))\n", encoding="utf-8"
    )
    artifact_paths["verifier"].write_text("# verifier identity\n", encoding="utf-8")
    artifact_paths["policy"].write_text('{"policy":"test"}', encoding="utf-8")
    artifact_paths["configuration"].write_text('{"case":"test"}', encoding="utf-8")
    attestation = ArtifactAttestation.create(manifest, artifact_paths)
    auth = AuthorizationService({
        "test-engineer": AuthorizationGrant(
            "test-engineer", frozenset({task.operation}), frozenset({"execute"})
        )
    }, authority_id="test-supervised-authority", signing_key=AUTHORITY_KEY, trusted_public_keys=AUTHORITY_PUBLIC_KEYS).require(
        task_id=task.task_id,
        operation=task.operation,
        input_hash=task.input_hash,
        manifest=manifest,
        principal_id="test-engineer",
        action="run",
        scope="execute",
    )
    return manifest, attestation, auth


def test_engine_runs_attested_bundle_in_supervised_mode_and_closes(tmp_path):
    task = TaskSpec("cal010-supervised-pass", "solve", {"case": "truss"})
    manifest, attestation, auth = _governed_inputs(tmp_path, task)
    with EvidenceLedger(tmp_path / "cal.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"solve": lambda _: {"value": -1}}),
            ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS,
        )
        record = engine.run(
            task,
            OutputVerifier(),
            version_manifest=manifest,
            authorization_event=auth,
            artifact_attestation=attestation,
            supervised_command=(sys.executable, "-I", "solver"),
            supervised_bundle_root=tmp_path / "bundles",
        )
        assert record.execution.output == {"value": 42}
        assert record.verification.verdict is Verdict.PASS
        closure = ledger.verify_run_closure(
            next(
                event.payload["run_id"] for event in ledger.replay()
                if event.event_type == "cal.run.started"
            ), trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS
        )
        assert closure.valid, closure.errors


def test_engine_abstains_on_malformed_supervised_output(tmp_path):
    task = TaskSpec("cal010-supervised-bad-json", "solve", {"case": "truss"})
    manifest, attestation, auth = _governed_inputs(tmp_path, task)
    artifact_paths = {item.role: item.path for item in attestation.artifacts}
    from pathlib import Path
    Path(artifact_paths["solver"]).write_text("print('not-json')\n", encoding="utf-8")
    attestation = ArtifactAttestation.create(manifest, artifact_paths)
    # Authorization remains bound to task, input and manifest; artifact bytes are separately attested.
    with EvidenceLedger(tmp_path / "cal-bad.sqlite") as ledger:
        engine = CALEngine(RegistryExecutor({"solve": lambda _: {"value": 42}}), ledger, trusted_authority_public_keys=AUTHORITY_PUBLIC_KEYS)
        record = engine.run(
            task,
            OutputVerifier(),
            version_manifest=manifest,
            authorization_event=auth,
            artifact_attestation=attestation,
            supervised_command=(sys.executable, "-I", "solver"),
            supervised_bundle_root=tmp_path / "bundles-bad",
        )
        assert record.execution.status.value == "FAILED"
        assert record.execution.error_code == "SUPERVISED_OUTPUT_INVALID"
        assert record.verification.verdict is Verdict.ABSTAIN
