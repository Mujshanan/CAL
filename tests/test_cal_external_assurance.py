import hashlib
import json
import subprocess
import sys
import textwrap

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import pytest

from cal import (
    AuthorizationGrant, AuthorizationService, EvidenceLedger, TaskSpec,
    Verdict, VerificationResult, VersionManifest, content_hash,
)
from cal.attestation import ArtifactAttestation
from cal.external_assurance import ExternalAssuranceService


AUTHORITY_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
AUTHORITY_ID = "external-assurance-authority"
AUTHORITY_PUBLIC_KEYS = {
    AUTHORITY_ID: AUTHORITY_KEY.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
}


def signed_authorization(grants):
    return AuthorizationService(
        grants, authority_id=AUTHORITY_ID, signing_key=AUTHORITY_KEY,
        trusted_public_keys=AUTHORITY_PUBLIC_KEYS,
    )


class TrussVerifier:
    verifier_id = "test.truss-reference"

    def verify(self, task, output):
        passed = output.get("displacement") == 0.01 and output.get("member_count") == 3
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason="Independent direct-stiffness comparison.",
            evidence={"member_count": output.get("member_count")},
        )


def setup_service(tmp_path):
    artifact_dir = tmp_path / "trusted"
    artifact_dir.mkdir()
    files = {}
    for role in ("solver", "verifier", "policy", "configuration"):
        path = artifact_dir / f"{role}.txt"
        path.write_text(f"trusted {role} artifact", encoding="utf-8")
        files[role] = path
    manifest = VersionManifest("c1", "t1", "m1", "solver-1", "policy-1", "verifier-1")
    attestation = ArtifactAttestation.create(manifest, files)
    TrussVerifier.verifier_sha256 = next(
        item.sha256 for item in attestation.artifacts if item.role == "verifier"
    )
    task = TaskSpec("truss-task-01", "linear_static_truss", {"nodes": 4, "members": 3})
    grants = {
        "host-service": AuthorizationGrant(
            "host-service", frozenset({"linear_static_truss"}), frozenset({"execute"})
        )
    }
    ledger = EvidenceLedger(tmp_path / "cal.sqlite")
    service = ExternalAssuranceService(
        ledger=ledger,
        authorization=signed_authorization(grants),
        principal_id="host-service",
        artifact_roots=(artifact_dir,),
        verifiers={TrussVerifier.verifier_id: TrussVerifier()},
    )
    descriptors = [
        {"role": item.role, "path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
        for item in attestation.artifacts
    ]
    admit = {
        "protocol": "cal.external-assurance/1",
        "request_id": "admit-request-1",
        "operation": "admit_execution",
        "payload": {
            "schema_version": 1,
            "execution": {
                "project_id": "tessera-project", "revision_id": "rev-7", "run_id": "run-1",
                "external_system": "openseespy", "adapter_id": "tessera.openseespy",
                "adapter_version": "0.1.0", "operation": task.operation,
                "input": dict(task.inputs), "input_hash": task.input_hash,
                "model_fingerprint": content_hash({"model": "three-member-truss"}),
            },
            "cal_binding": {
                "task": {"task_id": task.task_id, "operation": task.operation,
                         "inputs": dict(task.inputs), "input_hash": task.input_hash},
                "version_manifest": {
                    "contract_version": manifest.contract_version,
                    "task_version": manifest.task_version,
                    "model_version": manifest.model_version,
                    "software_version": manifest.software_version,
                    "policy_version": manifest.policy_version,
                    "verifier_version": manifest.verifier_version,
                },
                "artifact_attestation": {
                    "manifest_hash": manifest.manifest_hash,
                    "attestation_hash": attestation.attestation_hash,
                    "artifacts": descriptors,
                },
            },
            "verifier": {
                "verifier_id": TrussVerifier.verifier_id, "verifier_version": "1.0",
                "verifier_sha256": next(x.sha256 for x in attestation.artifacts if x.role == "verifier"),
            },
        },
    }
    return service, ledger, admit


def test_external_admission_and_verification_are_durable_and_single_use(tmp_path):
    service, ledger, admit = setup_service(tmp_path)
    admitted = service.handle(admit)
    assert admitted["decision"] == "ADMIT"
    assert service.handle(admit) == admitted  # byte-identical request idempotency

    # Reconstruct the service over the same durable ledger, as after process restart.
    from cal import AuthorizationGrant
    restored_auth = signed_authorization({
        "host-service": AuthorizationGrant(
            "host-service", frozenset({"linear_static_truss"}), frozenset({"execute"})
        )
    })
    restored = ExternalAssuranceService(
        ledger=ledger, authorization=restored_auth, principal_id="host-service",
        artifact_roots=(tmp_path / "trusted",),
        verifiers={TrussVerifier.verifier_id: TrussVerifier()},
    )
    assert restored.handle(admit) == admitted

    verify = {
        "protocol": "cal.external-assurance/1",
        "request_id": "verify-request-1",
        "operation": "verify_external_result",
        "payload": {
            "schema_version": 1,
            "admission_id": admitted["admission_id"],
            "binding_hash": admitted["binding_hash"],
            "execution_result": {
                "project_id": "tessera-project", "revision_id": "rev-7",
                "run_id": "run-1", "external_system": "openseespy",
                "adapter_id": "tessera.openseespy", "adapter_version": "0.1.0",
                "operation": "linear_static_truss",
                "input_hash": content_hash({"nodes": 4, "members": 3}),
                "model_fingerprint": content_hash({"model": "three-member-truss"}),
                "status": "SUCCEEDED", "return_code": 0,
                "output": {"displacement": 0.01, "member_count": 3},
                "stdout_sha256": hashlib.sha256(b"").hexdigest(),
                "stderr_sha256": hashlib.sha256(b"").hexdigest(),
            },
        },
    }
    verified = restored.handle(verify)
    assert verified["decision"] == "PASS"
    assert verified["ledger"]["closure_valid"] is True
    replay = dict(verify, request_id="verify-request-2")
    assert restored.handle(replay)["error_code"] == "ADMISSION_ALREADY_CONSUMED"
    assert ledger.verify().valid
    ledger.close()


def test_external_admission_rejects_artifact_outside_trusted_root(tmp_path):
    service, ledger, admit = setup_service(tmp_path)
    artifact = admit["payload"]["cal_binding"]["artifact_attestation"]["artifacts"][0]
    outside = tmp_path / "outside.txt"
    outside.write_text("not trusted", encoding="utf-8")
    artifact["path"] = str(outside)
    artifact["sha256"] = hashlib.sha256(b"not trusted").hexdigest()
    artifact["size_bytes"] = len(b"not trusted")
    result = service.handle(admit)
    assert result["decision"] == "ABSTAIN"
    ledger.close()


def test_request_id_cannot_be_reused_for_different_content(tmp_path):
    service, ledger, admit = setup_service(tmp_path)
    service.handle(admit)
    altered = {**admit, "payload": {**admit["payload"], "execution": {
        **admit["payload"]["execution"], "run_id": "other-run"
    }}}
    with pytest.raises(ValueError, match="REQUEST_ID_REUSE"):
        service.handle(altered)
    ledger.close()



def test_ndjson_stdio_round_trip_across_two_processes(tmp_path):
    service, ledger, admit = setup_service(tmp_path)
    verifier_digest = TrussVerifier.verifier_sha256
    ledger_path = ledger.path
    artifact_root = tmp_path / "trusted"
    ledger.close()

    child = textwrap.dedent("""
        import sys
        from cal import AuthorizationGrant, AuthorizationService, EvidenceLedger, Verdict, VerificationResult
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cal.external_assurance import ExternalAssuranceService, serve_stdio

        class ChildVerifier:
            verifier_id = "test.truss-reference"
            def __init__(self, digest):
                self.verifier_sha256 = digest
            def verify(self, task, output):
                passed = output.get("displacement") == 0.01 and output.get("member_count") == 3
                return VerificationResult(
                    verdict=Verdict.PASS if passed else Verdict.FAIL,
                    verifier_id=self.verifier_id,
                    reason="Child-process independent reference check.",
                    evidence={"member_count": output.get("member_count")},
                )

        ledger = EvidenceLedger(sys.argv[1])
        auth = AuthorizationService({
            "host-service": AuthorizationGrant(
                "host-service", frozenset({"linear_static_truss"}), frozenset({"execute"})
            )
        }, authority_id="external-assurance-authority",
           signing_key=Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33))),
           trusted_public_keys={"external-assurance-authority":
               Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33))).public_key().public_bytes(
                   __import__("cryptography.hazmat.primitives.serialization", fromlist=["Encoding"]).Encoding.Raw,
                   __import__("cryptography.hazmat.primitives.serialization", fromlist=["PublicFormat"]).PublicFormat.Raw,
               )})
        service = ExternalAssuranceService(
            ledger=ledger, authorization=auth, principal_id="host-service",
            artifact_roots=(sys.argv[2],),
            verifiers={"test.truss-reference": ChildVerifier(sys.argv[3])},
        )
        serve_stdio(service)
        ledger.close()
    """)
    admitted_proc = subprocess.run(
        [sys.executable, "-c", child, str(ledger_path), str(artifact_root), verifier_digest],
        input=json.dumps(admit) + "\n", text=True, capture_output=True, check=True,
    )
    assert admitted_proc.stderr == ""
    admitted = json.loads(admitted_proc.stdout)
    assert admitted["decision"] == "ADMIT"
    verify = {
        "protocol": "cal.external-assurance/1",
        "request_id": "stdio-verify-1",
        "operation": "verify_external_result",
        "payload": {
            "schema_version": 1,
            "admission_id": admitted["admission_id"],
            "binding_hash": admitted["binding_hash"],
            "execution_result": {
                "project_id": "tessera-project", "revision_id": "rev-7",
                "run_id": "run-1", "external_system": "openseespy",
                "adapter_id": "tessera.openseespy", "adapter_version": "0.1.0",
                "operation": "linear_static_truss",
                "input_hash": content_hash({"nodes": 4, "members": 3}),
                "model_fingerprint": content_hash({"model": "three-member-truss"}),
                "status": "SUCCEEDED", "return_code": 0,
                "output": {"displacement": 0.01, "member_count": 3},
                "stdout_sha256": hashlib.sha256(b"solver stdout").hexdigest(),
                "stderr_sha256": hashlib.sha256(b"").hexdigest(),
            },
        },
    }
    verified_proc = subprocess.run(
        [sys.executable, "-c", child, str(ledger_path), str(artifact_root), verifier_digest],
        input=json.dumps(verify) + "\n", text=True, capture_output=True, check=True,
    )
    assert verified_proc.stderr == ""
    verified = json.loads(verified_proc.stdout)
    assert verified["decision"] == "PASS"
    assert verified["ledger"]["closure_valid"] is True


@pytest.mark.parametrize(
    "field",
    [
        "project_id", "revision_id", "run_id", "external_system", "adapter_id",
        "adapter_version", "operation", "input_hash", "model_fingerprint",
    ],
)
def test_external_result_rejects_mismatched_run_identity(tmp_path, field):
    service, ledger, admit = setup_service(tmp_path)
    admitted = service.handle(admit)
    result = {
        "project_id": "tessera-project", "revision_id": "rev-7",
        "run_id": "run-1", "external_system": "openseespy",
        "adapter_id": "tessera.openseespy", "adapter_version": "0.1.0",
        "operation": "linear_static_truss",
        "input_hash": content_hash({"nodes": 4, "members": 3}),
        "model_fingerprint": content_hash({"model": "three-member-truss"}),
        "status": "SUCCEEDED", "return_code": 0,
        "output": {"displacement": 0.01, "member_count": 3},
    }
    result[field] = "tampered-" + field
    request = {
        "protocol": "cal.external-assurance/1",
        "request_id": "identity-check-" + field,
        "operation": "verify_external_result",
        "payload": {
            "schema_version": 1,
            "admission_id": admitted["admission_id"],
            "binding_hash": admitted["binding_hash"],
            "execution_result": result,
        },
    }
    response = service.handle(request)
    assert response["decision"] == "ABSTAIN"
    assert response["error_code"] == "RESULT_IDENTITY_MISMATCH"
    ledger.close()


def test_external_result_requires_complete_run_identity(tmp_path):
    service, ledger, admit = setup_service(tmp_path)
    admitted = service.handle(admit)
    request = {
        "protocol": "cal.external-assurance/1",
        "request_id": "identity-missing-field",
        "operation": "verify_external_result",
        "payload": {
            "schema_version": 1,
            "admission_id": admitted["admission_id"],
            "binding_hash": admitted["binding_hash"],
            "execution_result": {
                "external_system": "openseespy", "adapter_id": "tessera.openseespy",
                "run_id": "run-1", "status": "SUCCEEDED", "return_code": 0,
                "output": {"displacement": 0.01, "member_count": 3},
            },
        },
    }
    response = service.handle(request)
    assert response["decision"] == "ABSTAIN"
    assert response["error_code"] == "RESULT_IDENTITY_MISMATCH"
    ledger.close()


def test_external_result_rejects_verifier_identity_mismatch(tmp_path):
    service, ledger, admit = setup_service(tmp_path)
    admitted = service.handle(admit)

    class SpoofingVerifier(TrussVerifier):
        def verify(self, task, output):
            result = super().verify(task, output)
            return VerificationResult(
                verdict=result.verdict,
                verifier_id="unregistered.spoof",
                reason=result.reason,
                evidence=result.evidence,
            )

    service.verifiers[TrussVerifier.verifier_id] = SpoofingVerifier()
    request = {
        "protocol": "cal.external-assurance/1",
        "request_id": "verifier-identity-mismatch",
        "operation": "verify_external_result",
        "payload": {
            "schema_version": 1,
            "admission_id": admitted["admission_id"],
            "binding_hash": admitted["binding_hash"],
            "execution_result": {
                "project_id": "tessera-project", "revision_id": "rev-7",
                "run_id": "run-1", "external_system": "openseespy",
                "adapter_id": "tessera.openseespy", "adapter_version": "0.1.0",
                "operation": "linear_static_truss",
                "input_hash": content_hash({"nodes": 4, "members": 3}),
                "model_fingerprint": content_hash({"model": "three-member-truss"}),
                "status": "SUCCEEDED", "return_code": 0,
                "output": {"displacement": 0.01, "member_count": 3},
            },
        },
    }
    response = service.handle(request)
    assert response["decision"] == "ABSTAIN"
    assert response["error_code"] == "VERIFIER_IDENTITY_MISMATCH"
    ledger.close()



def test_external_assurance_restart_rejects_tampered_persisted_authorization(tmp_path):
    import base64
    import sqlite3

    service, ledger, admit = setup_service(tmp_path)
    response = service.handle(admit)
    assert response["decision"] == "ADMIT"
    ledger_path = ledger.path
    ledger.close()

    connection = sqlite3.connect(ledger_path)
    row = connection.execute(
        "SELECT sequence, payload_json FROM ledger_events WHERE event_type = 'cal.authorization'"
    ).fetchone()
    assert row is not None
    payload = json.loads(row[1])
    payload["signature_b64"] = base64.b64encode(bytes(64)).decode("ascii")
    connection.execute(
        "UPDATE ledger_events SET payload_json = ? WHERE sequence = ?",
        (json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False), row[0]),
    )
    connection.commit()
    connection.close()

    reopened = EvidenceLedger(ledger_path)
    with pytest.raises(ValueError, match="signature is invalid"):
        ExternalAssuranceService(
            ledger=reopened,
            authorization=signed_authorization({
                "host-service": AuthorizationGrant(
                    "host-service", frozenset({"linear_static_truss"}), frozenset({"execute"})
                )
            }),
            principal_id="host-service",
            artifact_roots=(tmp_path / "trusted",),
            verifiers={TrussVerifier.verifier_id: TrussVerifier()},
        )
    reopened.close()
