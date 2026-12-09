"""Process-isolated external execution assurance protocol for CAL-010.

CAL does not launch external solvers in this mode. A host process owns solver
execution; this service admits a bound run and independently verifies its result.
"""
from __future__ import annotations

import hashlib
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Mapping, Protocol

from .attestation import ArtifactAttestation
from .contracts import TaskSpec, Verdict, content_hash
from .governance import AuthorizationEvent, AuthorizationService, VersionManifest
from .ledger import EvidenceLedger

PROTOCOL = "cal.external-assurance/1"
MAX_LINE_BYTES = 1_048_576


class ExternalVerifier(Protocol):
    verifier_id: str

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> Any: ...


class ExternalAssuranceService:
    """Fail-closed admission/verification service with durable CAL ledger events."""

    def __init__(
        self,
        *,
        ledger: EvidenceLedger,
        authorization: AuthorizationService,
        principal_id: str,
        artifact_roots: tuple[str | Path, ...],
        verifiers: Mapping[str, ExternalVerifier],
    ) -> None:
        if not principal_id.strip():
            raise ValueError("host-configured principal_id is required")
        self.ledger = ledger
        self.authorization = authorization
        self.principal_id = principal_id
        self.artifact_roots = tuple(Path(p).resolve() for p in artifact_roots)
        self.verifiers = dict(verifiers)
        self._responses: dict[str, tuple[str, dict[str, Any]]] = {}
        self._restore_authorization_events()
        self._load_responses()

    def _restore_authorization_events(self) -> None:
        restored: list[AuthorizationEvent] = []
        for event in self.ledger.replay():
            if event.event_type == "cal.authorization":
                restored.append(AuthorizationEvent(**dict(event.payload)))
        previous = None
        for index, event in enumerate(restored):
            unsigned = {
                "sequence": event.sequence, "task_id": event.task_id,
                "operation": event.operation, "input_hash": event.input_hash,
                "manifest_hash": event.manifest_hash, "principal_id": event.principal_id,
                "action": event.action, "scope": event.scope, "authorized": event.authorized,
                "reason": event.reason, "previous_event_hash": event.previous_event_hash,
            }
            if event.sequence != index or event.previous_event_hash != previous:
                raise RuntimeError("persisted CAL authorization chain is discontinuous")
            if content_hash(unsigned) != event.event_hash:
                raise RuntimeError("persisted CAL authorization event hash is invalid")
            previous = event.event_hash
        self.authorization._events.extend(restored)

    def _load_responses(self) -> None:
        # Idempotency records are persisted as ledger events, so a process restart
        # cannot silently reinterpret an already accepted request.
        for event in self.ledger.replay():
            if event.event_type == "cal.external.request":
                payload = dict(event.payload)
                self._responses[payload["request_id"]] = (
                    payload["request_hash"], dict(payload["response"])
                )

    def _artifact_attestation(
        self, manifest: VersionManifest, descriptors: list[dict[str, Any]]
    ) -> ArtifactAttestation:
        roles = {"solver", "verifier", "policy", "configuration"}
        if len(descriptors) != 4 or {item.get("role") for item in descriptors} != roles:
            raise ValueError("artifact roles must be exactly solver/verifier/policy/configuration")
        files: dict[str, Path] = {}
        for item in descriptors:
            path = Path(item["path"])
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"{item['role']} artifact is not a regular non-symlink file")
            resolved = path.resolve(strict=True)
            if not any(resolved.is_relative_to(root) for root in self.artifact_roots):
                raise ValueError(f"{item['role']} artifact is outside configured trusted roots")
            raw = resolved.read_bytes()
            if hashlib.sha256(raw).hexdigest() != item.get("sha256"):
                raise ValueError(f"{item['role']} artifact digest mismatch")
            if len(raw) != item.get("size_bytes"):
                raise ValueError(f"{item['role']} artifact size mismatch")
            files[item["role"]] = resolved
        attestation = ArtifactAttestation.create(manifest, files)
        if attestation.attestation_hash != descriptors_attestation_hash(descriptors, manifest):
            # Caller hash is only a consistency check; actual bytes were independently read.
            raise ValueError("artifact attestation hash mismatch")
        return attestation

    def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        request_id = request.get("request_id")
        if not isinstance(request_id, str) or not request_id:
            raise ValueError("request_id is required")
        if request.get("protocol") != PROTOCOL:
            raise ValueError("unsupported protocol")
        operation = request.get("operation")
        if operation not in {"admit_execution", "verify_external_result"}:
            raise ValueError("unsupported operation")
        request_hash = content_hash(request)
        previous = self._responses.get(request_id)
        if previous:
            if previous[0] != request_hash:
                raise ValueError("REQUEST_ID_REUSE_WITH_DIFFERENT_CONTENT")
            return previous[1]
        payload = request.get("payload")
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("payload schema_version=1 is required")
        try:
            if operation == "admit_execution":
                response = self._admit(request_id, payload)
            else:
                response = self._verify(request_id, payload)
        except (KeyError, TypeError, ValueError, OSError):
            response = {
                "ok": False, "decision": "ABSTAIN",
                "error_code": "ADMISSION_VALIDATION_FAILED" if operation == "admit_execution"
                else "RESULT_VALIDATION_FAILED",
            }
        response = {"protocol": PROTOCOL, "request_id": request_id, **response}
        self.ledger.append(
            event_type="cal.external.request",
            aggregate_id=request_id,
            payload={"request_id": request_id, "request_hash": request_hash, "response": response},
        )
        integrity = self.ledger.verify()
        if not integrity.valid:
            raise RuntimeError("CAL ledger integrity failed after request persistence")
        self._responses[request_id] = (request_hash, response)
        return response

    def _admit(self, request_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        execution = payload["execution"]
        binding = payload["cal_binding"]
        task_data = binding["task"]
        task = TaskSpec(task_data["task_id"], task_data["operation"], task_data["inputs"])
        manifest = VersionManifest(**binding["version_manifest"])
        if task.input_hash != task_data["input_hash"] or task.input_hash != execution["input_hash"]:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "INPUT_HASH_MISMATCH"}
        if dict(execution.get("input", {})) != dict(task.inputs):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "EXECUTION_INPUT_MISMATCH"}
        if not execution.get("model_fingerprint"):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "MODEL_FINGERPRINT_MISSING"}
        if task.operation != execution["operation"]:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "OPERATION_MISMATCH"}
        if not execution.get("project_id") or not execution.get("revision_id") or not execution.get("run_id"):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "EXECUTION_IDENTITY_MISSING"}
        verifier_data = payload["verifier"]
        verifier = self.verifiers.get(verifier_data["verifier_id"])
        if verifier is None or verifier.verifier_id != verifier_data["verifier_id"]:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "VERIFIER_NOT_REGISTERED"}
        attestation = self._artifact_attestation(
            manifest, binding["artifact_attestation"]["artifacts"]
        )
        if attestation.attestation_hash != binding["artifact_attestation"]["attestation_hash"]:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "ATTESTATION_MISMATCH"}
        verifier_artifact = next(x for x in attestation.artifacts if x.role == "verifier")
        registered_digest = getattr(verifier, "verifier_sha256", None)
        if (
            verifier_artifact.sha256 != verifier_data["verifier_sha256"]
            or registered_digest != verifier_data["verifier_sha256"]
            or not verifier_data.get("verifier_version")
        ):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "VERIFIER_DIGEST_MISMATCH"}
        auth = self.authorization.authorize(
            task_id=task.task_id,
            operation=task.operation,
            input_hash=task.input_hash,
            manifest=manifest,
            principal_id=self.principal_id,
            action="admit_execution",
            scope="execute",
        )
        auth_event = self.ledger.append_authorization_event(auth)
        if not auth.authorized:
            integrity = self.ledger.verify()
            return {
                "ok": False, "decision": "REJECT", "error_code": "AUTHORIZATION_DENIED",
                "ledger": {"sequence": auth_event.sequence, "event_hash": auth_event.event_hash,
                           "integrity_valid": integrity.valid},
            }
        admission_id = str(uuid.uuid4())
        binding_payload = {
            "project_id": execution["project_id"],
            "revision_id": execution["revision_id"],
            "run_id": execution["run_id"],
            "external_system": execution["external_system"],
            "adapter_id": execution["adapter_id"],
            "adapter_version": execution["adapter_version"],
            "operation": execution["operation"],
            "input_hash": task.input_hash,
            "model_fingerprint": execution["model_fingerprint"],
            "manifest_hash": manifest.manifest_hash,
            "authorization_event_hash": auth.event_hash,
            "artifact_attestation_hash": attestation.attestation_hash,
            "verifier_id": verifier.verifier_id,
            "verifier_sha256": verifier_artifact.sha256,
        }
        binding_hash = content_hash(binding_payload)
        event = self.ledger.append(
            event_type="cal.external.admitted",
            aggregate_id=admission_id,
            payload={
                "admission_id": admission_id,
                "binding": binding_payload,
                "binding_hash": binding_hash,
                "task": {"task_id": task.task_id, "operation": task.operation, "inputs": dict(task.inputs)},
                "state": "ADMITTED",
            },
        )
        check = self.ledger.verify()
        if not check.valid:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "LEDGER_INVALID"}
        return {
            "ok": True, "decision": "ADMIT", "admission_id": admission_id,
            "binding_hash": binding_hash,
            "ledger": {"sequence": event.sequence, "event_hash": event.event_hash},
        }

    def _verify(self, request_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        admission_id = payload["admission_id"]
        admitted = [
            e for e in self.ledger.replay(aggregate_id=admission_id)
            if e.event_type == "cal.external.admitted"
        ]
        if len(admitted) != 1:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "ADMISSION_NOT_FOUND"}
        admission = admitted[0]
        binding = dict(admission.payload["binding"])
        if payload.get("binding_hash") != admission.payload["binding_hash"]:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "BINDING_HASH_MISMATCH"}
        result = payload["execution_result"]
        if any(result.get(key) != binding.get(expected) for key, expected in (
            ("external_system", "external_system"), ("adapter_id", "adapter_id"), ("run_id", "run_id")
        )):
            return {"ok": False, "decision": "ABSTAIN", "error_code": "RESULT_IDENTITY_MISMATCH"}
        prior = [
            e for e in self.ledger.replay(aggregate_id=admission_id)
            if e.event_type == "cal.external.verified"
        ]
        if prior:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "ADMISSION_ALREADY_CONSUMED"}
        if result.get("status") != "SUCCEEDED" or result.get("return_code") != 0:
            verdict, reason, evidence = Verdict.FAIL, "External execution did not succeed.", {}
        else:
            verifier = self.verifiers.get(binding["verifier_id"])
            if verifier is None:
                return {"ok": False, "decision": "ABSTAIN", "error_code": "VERIFIER_UNAVAILABLE"}
            task_data = admission.payload["task"]
            task = TaskSpec(task_data["task_id"], task_data["operation"], task_data["inputs"])
            output = result.get("output")
            if not isinstance(output, dict):
                return {"ok": False, "decision": "ABSTAIN", "error_code": "OUTPUT_NOT_OBJECT"}
            verified = verifier.verify(task, output)
            verdict, reason, evidence = verified.verdict, verified.reason, dict(verified.evidence)
        result_hash = content_hash(result)
        event = self.ledger.append(
            event_type="cal.external.verified",
            aggregate_id=admission_id,
            payload={
                "admission_id": admission_id, "binding_hash": payload["binding_hash"],
                "result_hash": result_hash, "verdict": verdict.value,
                "verifier_id": binding["verifier_id"], "reason": reason, "evidence": evidence,
                "request_id": request_id,
            },
        )
        integrity = self.ledger.verify()
        if not integrity.valid:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "LEDGER_INVALID"}
        run_events = [
            item for item in self.ledger.replay(aggregate_id=admission_id)
            if item.event_type in {"cal.external.admitted", "cal.external.verified"}
        ]
        closure_valid = (
            integrity.valid and len(run_events) == 2
            and run_events[0].event_type == "cal.external.admitted"
            and run_events[1].event_type == "cal.external.verified"
            and run_events[1].payload.get("binding_hash") == admission.payload["binding_hash"]
            and run_events[1].payload.get("result_hash") == result_hash
        )
        if not closure_valid:
            return {"ok": False, "decision": "ABSTAIN", "error_code": "RUN_CLOSURE_INVALID"}
        return {
            "ok": True, "decision": verdict.value, "admission_id": admission_id,
            "binding_hash": payload["binding_hash"], "result_hash": result_hash,
            "verdict": {"verdict": verdict.value, "verifier_id": binding["verifier_id"],
                        "reason": reason, "evidence": evidence},
            "ledger": {"sequence": event.sequence, "event_hash": event.event_hash,
                       "closure_valid": closure_valid},
        }


def descriptors_attestation_hash(descriptors: list[dict[str, Any]], manifest: VersionManifest) -> str:
    """Compute the CAL ArtifactAttestation hash from caller descriptor metadata."""
    from .attestation import ArtifactAttestation, ArtifactDigest
    items = tuple(ArtifactDigest(
        role=item["role"], path=str(Path(item["path"]).resolve()),
        sha256=item["sha256"], size_bytes=item["size_bytes"],
    ) for item in sorted(descriptors, key=lambda x: x["role"]))
    return content_hash(ArtifactAttestation._payload(manifest.manifest_hash, items))


def serve_stdio(service: ExternalAssuranceService) -> None:
    """Serve one request per line. stdout is reserved exclusively for JSON responses."""
    for raw in sys.stdin.buffer:
        if len(raw) > MAX_LINE_BYTES:
            response = {"protocol": PROTOCOL, "request_id": None, "ok": False,
                        "decision": "ABSTAIN", "error_code": "REQUEST_TOO_LARGE"}
        else:
            try:
                request = json.loads(raw.decode("utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
                response = service.handle(request)
            except Exception as exc:  # noqa: BLE001 - protocol boundary must fail closed
                print(f"CAL sidecar request rejected: {type(exc).__name__}: {exc}", file=sys.stderr)
                response = {"protocol": PROTOCOL, "request_id": None, "ok": False,
                            "decision": "ABSTAIN", "error_code": "INVALID_REQUEST"}
        sys.stdout.write(json.dumps(response, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n")
        sys.stdout.flush()
