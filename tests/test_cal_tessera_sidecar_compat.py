from __future__ import annotations

import hashlib
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from cal import (
    ArtifactAttestation,
    AuthorizationGrant,
    AuthorizationService,
    EvidenceLedger,
    TaskSpec,
    Verdict,
    VerificationResult,
    VersionManifest,
)
from cal.external_assurance import ExternalAssuranceService, PROTOCOL


class _TesseraContractVerifier:
    verifier_id = "tessera.truss-independent-reconciliation"

    def __init__(self, verifier_sha256: str) -> None:
        self.verifier_sha256 = verifier_sha256

    def verify(self, task: TaskSpec, output):
        assert task.operation == "structural.reconcile"
        assert output["solver_result"] == output["reference_result"]
        return VerificationResult(
            verdict=Verdict.PASS,
            verifier_id=self.verifier_id,
            reason="Tessera solver and independent reference agree.",
            evidence={"checks": {"displacements": True, "reactions": True, "axial_forces": True}},
        )


def test_tessera_external_assurance_protocol_admit_verify_and_close(tmp_path: Path) -> None:
    principal = "tessera-structural-runtime"
    operation = "structural.reconcile"
    artifacts = {
        "solver": tmp_path / "opensees_truss.py",
        "verifier": tmp_path / "cal_truss_verifier.py",
        "policy": tmp_path / "cal_structural_policy.json",
        "configuration": tmp_path / "cal_structural_integration.json",
    }
    for role, path in artifacts.items():
        path.write_text(f"test artifact: {role}\n", encoding="utf-8")

    verifier_sha256 = hashlib.sha256(artifacts["verifier"].read_bytes()).hexdigest()
    verifier = _TesseraContractVerifier(verifier_sha256)
    manifest = VersionManifest(
        contract_version="tessera-cal-sidecar-0.1",
        task_version="truss-reconciliation-0.2",
        model_version="a" * 64,
        software_version="tessera-engineering-0.1.0",
        policy_version=hashlib.sha256(artifacts["policy"].read_bytes()).hexdigest(),
        verifier_version=verifier_sha256,
    )
    attestation = ArtifactAttestation.create(manifest, artifacts)
    inputs = {
        "model": {"nodes": {"A": [0.0, 0.0], "B": [1.0, 0.0]}},
        "load_case": {"load_N": 100.0},
        "tolerances": {"displacement_m": 1e-10, "reaction_N": 1e-5, "axial_force_N": 1e-5},
    }
    task = TaskSpec(
        task_id="PROJECT-001:REV-001:RUN-001:structural-reconciliation",
        operation=operation,
        inputs=inputs,
    )
    authority_key = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
    authority_id = "tessera-cal-test-authority"
    trusted_public_keys = {
        authority_id: authority_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
    }
    authorization = AuthorizationService({
        principal: AuthorizationGrant(
            principal_id=principal,
            operations=frozenset({operation}),
            scopes=frozenset({"execute"}),
        )
    }, authority_id=authority_id, signing_key=authority_key,
       trusted_public_keys=trusted_public_keys)
    assert set(authorization.grants) == {principal}

    ledger_path = tmp_path / "cal-evidence.sqlite"
    with EvidenceLedger(ledger_path) as ledger:
        service = ExternalAssuranceService(
            ledger=ledger,
            authorization=authorization,
            principal_id=principal,
            artifact_roots=(tmp_path,),
            verifiers={verifier.verifier_id: verifier},
        )
        admission_request = {
            "protocol": PROTOCOL,
            "request_id": "tessera-admission-001",
            "operation": "admit_execution",
            "payload": {
                "schema_version": 1,
                "execution": {
                    "project_id": "PROJECT-001",
                    "revision_id": "REV-001",
                    "run_id": "RUN-001",
                    "external_system": "OpenSeesPy",
                    "adapter_id": "tessera.openseespy",
                    "adapter_version": "0.2.0",
                    "operation": operation,
                    "input": inputs,
                    "input_hash": task.input_hash,
                    "model_fingerprint": "a" * 64,
                },
                "cal_binding": {
                    "task": {
                        "task_id": task.task_id,
                        "operation": task.operation,
                        "inputs": inputs,
                        "input_hash": task.input_hash,
                    },
                    "version_manifest": {
                        "contract_version": manifest.contract_version,
                        "task_version": manifest.task_version,
                        "model_version": manifest.model_version,
                        "software_version": manifest.software_version,
                        "policy_version": manifest.policy_version,
                        "verifier_version": manifest.verifier_version,
                    },
                    "artifact_attestation": {
                        "manifest_hash": attestation.manifest_hash,
                        "attestation_hash": attestation.attestation_hash,
                        "artifacts": [
                            {
                                "role": item.role,
                                "path": item.path,
                                "sha256": item.sha256,
                                "size_bytes": item.size_bytes,
                            }
                            for item in attestation.artifacts
                        ],
                    },
                },
                "verifier": {
                    "verifier_id": verifier.verifier_id,
                    "verifier_version": verifier_sha256,
                    "verifier_sha256": verifier_sha256,
                },
            },
        }
        admitted = service.handle(admission_request)
        assert admitted["decision"] == "ADMIT", admitted
        assert admitted["protocol"] == PROTOCOL

        values = {"solver_result": {"axial_forces": {"AB": 100.0}}}
        verification_request = {
            "protocol": PROTOCOL,
            "request_id": "tessera-verification-001",
            "operation": "verify_external_result",
            "payload": {
                "schema_version": 1,
                "admission_id": admitted["admission_id"],
                "binding_hash": admitted["binding_hash"],
                "execution_result": {
                    "external_system": "OpenSeesPy",
                    "adapter_id": "tessera.openseespy",
                    "run_id": "RUN-001",
                    "status": "SUCCEEDED",
                    "return_code": 0,
                    "output": {
                        "solver_result": values["solver_result"],
                        "reference_result": values["solver_result"],
                        "tolerances": inputs["tolerances"],
                    },
                    "result_payload_sha256": "b" * 64,
                    "adapter_diagnostics_sha256": "c" * 64,
                },
            },
        }
        verified = service.handle(verification_request)
        assert verified["decision"] == "PASS", verified
        assert verified["ledger"]["closure_valid"] is True
        assert ledger.verify().valid
        events = ledger.replay(aggregate_id=admitted["admission_id"])
        assert [event.event_type for event in events] == [
            "cal.external.admitted",
            "cal.external.verified",
        ]
