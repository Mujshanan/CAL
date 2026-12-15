"""Typed Tessera graph envelope over CAL's existing external-assurance protocol.

This adapter does not execute graphs or verify engineering semantics. It binds a
canonical graph/runtime snapshot and node results into the existing CAL admission,
artifact-attestation, verifier, and evidence-ledger lifecycle.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .contracts import TaskSpec, canonical_json, content_hash
from .external_assurance import PROTOCOL


def _freeze_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_json(child) for key, child in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_json(child) for child in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw_json(child) for child in value]
    return value


@dataclass(frozen=True, slots=True)
class GraphNodeBinding:
    node_id: str
    implementation_ref: str
    implementation_version: str
    execution_class: str
    determinism_policy: str
    required_capabilities: tuple[str, ...]
    cal_policy: str

    def __post_init__(self) -> None:
        if not isinstance(self.required_capabilities, (tuple, list)):
            raise TypeError("required_capabilities must be a tuple or list of strings")
        required = (
            self.node_id, self.implementation_ref, self.implementation_version,
            self.execution_class, self.determinism_policy, self.cal_policy,
        )
        if any(not isinstance(value, str) or not value.strip() for value in required):
            raise ValueError("graph node identity and policy fields must be non-empty")
        if self.cal_policy not in {"required", "exempt"}:
            raise ValueError("cal_policy must be 'required' or 'exempt'")
        capabilities = tuple(self.required_capabilities)
        if any(not isinstance(value, str) or not value.strip() for value in capabilities):
            raise ValueError("required_capabilities entries must be non-empty")
        if len(set(capabilities)) != len(capabilities):
            raise ValueError("required_capabilities must be unique")
        object.__setattr__(self, "required_capabilities", capabilities)

    def to_payload(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "implementation_ref": self.implementation_ref,
            "implementation_version": self.implementation_version,
            "execution_class": self.execution_class,
            "determinism_policy": self.determinism_policy,
            "required_capabilities": list(self.required_capabilities),
            "cal_policy": self.cal_policy,
        }


@dataclass(frozen=True, slots=True)
class GraphRunBinding:
    """Immutable identity snapshot for one Tessera canonical workflow graph."""

    project_id: str
    revision_id: str
    run_id: str
    graph_snapshot: Mapping[str, Any]
    external_inputs: Mapping[str, Any]
    runtime_snapshot: Mapping[str, Any]
    nodes: tuple[GraphNodeBinding, ...]
    adapter_version: str

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) or not value.strip() for value in (
            self.project_id, self.revision_id, self.run_id, self.adapter_version
        )):
            raise ValueError("project, revision, run, and adapter identities are required")
        nodes = tuple(self.nodes)
        if not nodes:
            raise ValueError("a graph run must contain at least one node")
        if not all(isinstance(node, GraphNodeBinding) for node in nodes):
            raise TypeError("nodes must contain GraphNodeBinding values")
        node_ids = [node.node_id for node in nodes]
        if len(set(node_ids)) != len(node_ids):
            raise ValueError("graph node IDs must be unique")
        for name in ("graph_snapshot", "external_inputs", "runtime_snapshot"):
            value = getattr(self, name)
            if not isinstance(value, Mapping):
                raise TypeError(f"{name} must be a mapping")
            detached = json.loads(canonical_json(_thaw_json(value)))
            object.__setattr__(self, name, _freeze_json(detached))
        object.__setattr__(self, "nodes", nodes)

        graph_nodes = self.graph_snapshot.get("nodes")
        node_types = self.graph_snapshot.get("node_types")
        if not isinstance(graph_nodes, tuple) or not isinstance(node_types, tuple):
            raise ValueError("graph_snapshot must contain canonical nodes and node_types arrays")
        instances = {item.get("node_id"): item for item in graph_nodes if isinstance(item, Mapping)}
        if len(instances) != len(graph_nodes) or set(instances) != set(node_ids):
            raise ValueError("node bindings must match the canonical graph node IDs exactly")
        manifests = {
            (item.get("type_id"), item.get("version")): item
            for item in node_types if isinstance(item, Mapping)
        }
        if len(manifests) != len(node_types):
            raise ValueError("canonical graph node type manifests must be unique objects")
        for binding in nodes:
            instance = instances[binding.node_id]
            manifest = manifests.get((instance.get("type_id"), instance.get("type_version")))
            if manifest is None:
                raise ValueError(f"missing canonical node type manifest for {binding.node_id}")
            expected = {
                "implementation_ref": binding.implementation_ref,
                "version": binding.implementation_version,
                "execution_class": binding.execution_class,
                "determinism_policy": binding.determinism_policy,
                "required_capabilities": list(binding.required_capabilities),
                "cal_policy": binding.cal_policy,
            }
            manifest_data = _thaw_json(manifest)
            if any(manifest_data.get(key) != value for key, value in expected.items()):
                raise ValueError(f"node policy binding does not match canonical manifest: {binding.node_id}")

    @property
    def graph_fingerprint(self) -> str:
        return content_hash(_thaw_json(self.graph_snapshot))

    @property
    def task(self) -> TaskSpec:
        return TaskSpec(
            task_id=self.run_id,
            operation="tessera.graph.execute",
            inputs={
                "project_id": self.project_id,
                "revision_id": self.revision_id,
                "run_id": self.run_id,
                "adapter_version": self.adapter_version,
                "graph_fingerprint": self.graph_fingerprint,
                "graph_snapshot": _thaw_json(self.graph_snapshot),
                "external_inputs": _thaw_json(self.external_inputs),
                "runtime_snapshot": _thaw_json(self.runtime_snapshot),
                "nodes": [node.to_payload() for node in self.nodes],
            },
        )

    @property
    def node_policy_hash(self) -> str:
        return content_hash([node.to_payload() for node in self.nodes])

    @property
    def binding_hash(self) -> str:
        return content_hash({
            "project_id": self.project_id,
            "revision_id": self.revision_id,
            "run_id": self.run_id,
            "graph_fingerprint": self.graph_fingerprint,
            "input_hash": self.task.input_hash,
            "node_policy_hash": self.node_policy_hash,
            "runtime_hash": content_hash(_thaw_json(self.runtime_snapshot)),
            "adapter_version": self.adapter_version,
        })

    def admission_request(
        self,
        *,
        request_id: str,
        version_manifest: Mapping[str, str],
        artifact_attestation: Mapping[str, Any],
        verifier: Mapping[str, str],
    ) -> dict[str, Any]:
        """Build a CAL external-assurance admission request; CAL performs admission."""
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("request_id is required")
        if not isinstance(version_manifest, Mapping) or not isinstance(artifact_attestation, Mapping) or not isinstance(verifier, Mapping):
            raise TypeError("version_manifest, artifact_attestation, and verifier must be mappings")
        task = self.task
        execution = {
            "project_id": self.project_id,
            "revision_id": self.revision_id,
            "run_id": self.run_id,
            "external_system": "tessera",
            "adapter_id": "tessera.graph-runtime",
            "adapter_version": self.adapter_version,
            "operation": task.operation,
            "input": dict(task.inputs),
            "input_hash": task.input_hash,
            "model_fingerprint": self.graph_fingerprint,
        }
        return {
            "protocol": PROTOCOL,
            "request_id": request_id,
            "operation": "admit_execution",
            "payload": {
                "schema_version": 1,
                "execution": execution,
                "cal_binding": {
                    "task": {
                        "task_id": task.task_id,
                        "operation": task.operation,
                        "inputs": dict(task.inputs),
                        "input_hash": task.input_hash,
                    },
                    "version_manifest": dict(version_manifest),
                    "artifact_attestation": dict(artifact_attestation),
                },
                "verifier": dict(verifier),
            },
        }

    def verification_request(
        self,
        *,
        request_id: str,
        admission_id: str,
        cal_binding_hash: str,
        status: str,
        return_code: int | None,
        node_results: Mapping[str, Mapping[str, Any]],
        outputs: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Build a result request after execution; CAL's registered verifier checks outputs."""
        if any(not isinstance(value, str) or not value.strip() for value in (request_id, admission_id, cal_binding_hash)):
            raise ValueError("request, admission, and CAL binding identities are required")
        if status not in {"SUCCEEDED", "FAILED"}:
            raise ValueError("status must be SUCCEEDED or FAILED")
        expected_ids = {node.node_id for node in self.nodes}
        if not isinstance(node_results, Mapping) or set(node_results) != expected_ids:
            raise ValueError("node_results must contain exactly the admitted graph node IDs")
        normalized: dict[str, dict[str, Any]] = {}
        for node_id in sorted(expected_ids):
            raw_item = node_results[node_id]
            if not isinstance(raw_item, Mapping):
                raise ValueError(f"node result for {node_id} must be a mapping")
            item = dict(raw_item)
            node_status = item.get("status")
            if node_status not in {"SUCCEEDED", "FAILED", "SKIPPED"}:
                raise ValueError(f"invalid execution status for node {node_id}")
            normalized[node_id] = item
        all_succeeded = all(item["status"] == "SUCCEEDED" for item in normalized.values())
        if status == "SUCCEEDED" and not all_succeeded:
            raise ValueError("a successful graph run requires every admitted node to succeed")
        if status == "FAILED" and all_succeeded:
            raise ValueError("a failed graph run must identify a non-successful node")
        if return_code is not None and (isinstance(return_code, bool) or not isinstance(return_code, int)):
            raise ValueError("return_code must be an integer or None")
        if status == "SUCCEEDED" and return_code not in (None, 0):
            raise ValueError("a successful graph run cannot have a nonzero return_code")
        if not isinstance(outputs, Mapping):
            raise ValueError("outputs must be a mapping")
        output = {
            "graph_fingerprint": self.graph_fingerprint,
            "graph_binding_hash": self.binding_hash,
            "node_policy_hash": self.node_policy_hash,
            "node_results": normalized,
            "outputs": dict(outputs),
        }
        content_hash(output)
        return {
            "protocol": PROTOCOL,
            "request_id": request_id,
            "operation": "verify_external_result",
            "payload": {
                "schema_version": 1,
                "admission_id": admission_id,
                "binding_hash": cal_binding_hash,
                "execution_result": {
                    "external_system": "tessera",
                    "adapter_id": "tessera.graph-runtime",
                    "run_id": self.run_id,
                    "status": status,
                    "return_code": return_code,
                    "output": output,
                },
            },
        }
