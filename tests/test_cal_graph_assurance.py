from __future__ import annotations

from dataclasses import replace

import pytest

from cal.contracts import content_hash
from cal.external_assurance import PROTOCOL
from cal.graph_assurance import GraphNodeBinding, GraphRunBinding


def graph_snapshot() -> dict:
    return {
        "schema": "TESSERA-WORKFLOW-GRAPH-0.2",
        "graph_id": "graph-1",
        "nodes": [
            {"node_id": "n1", "type_id": "tessera.input", "type_version": "1.0"},
            {"node_id": "n2", "type_id": "solver.linear-static", "type_version": "2.1"},
        ],
        "node_types": [
            {
                "type_id": "tessera.input", "version": "1.0",
                "implementation_ref": "tessera.input",
                "execution_class": "deterministic", "determinism_policy": "strict",
                "required_capabilities": [], "cal_policy": "required",
            },
            {
                "type_id": "solver.linear-static", "version": "2.1",
                "implementation_ref": "solver.linear-static",
                "execution_class": "deterministic", "determinism_policy": "strict",
                "required_capabilities": ["solver.linear"], "cal_policy": "required",
            },
        ],
        "edges": [{"source_node": "n1", "target_node": "n2"}],
    }


def make_binding() -> GraphRunBinding:
    return GraphRunBinding(
        project_id="project-1",
        revision_id="revision-4",
        run_id="run-9",
        graph_snapshot=graph_snapshot(),
        external_inputs={"load_case": "ULS-01", "scale": 1.0},
        runtime_snapshot={"python": "3.12", "tessera": "0.1.0"},
        nodes=(
            GraphNodeBinding("n1", "tessera.input", "1.0", "deterministic", "strict", (), "required"),
            GraphNodeBinding("n2", "solver.linear-static", "2.1", "deterministic", "strict",
                             ("solver.linear",), "required"),
        ),
        adapter_version="0.1.0",
    )


def test_graph_fingerprint_and_binding_are_content_bound() -> None:
    binding = make_binding()
    changed = replace(binding, external_inputs={"load_case": "SLS-01", "scale": 1.0})
    assert binding.graph_fingerprint == content_hash(dict(binding.graph_snapshot))
    assert binding.binding_hash != changed.binding_hash
    assert binding.task.input_hash != changed.task.input_hash


def test_graph_snapshot_is_detached_from_caller_mutation() -> None:
    graph = graph_snapshot()
    binding = GraphRunBinding(
        "p", "r", "run", graph, {}, {},
        (GraphNodeBinding("n1", "tessera.input", "1.0", "deterministic",
                          "strict", (), "required"),
         GraphNodeBinding("n2", "solver.linear-static", "2.1", "deterministic",
                          "strict", ("solver.linear",), "required")),
        "1",
    )
    original = binding.graph_fingerprint
    graph["nodes"][0]["node_id"] = "tampered"
    assert binding.graph_fingerprint == original


def test_graph_node_ids_must_match_canonical_snapshot() -> None:
    graph = graph_snapshot()
    graph["nodes"].pop()
    with pytest.raises(ValueError, match="match the canonical graph node IDs"):
        GraphRunBinding(
            "p", "r", "run", graph, {}, {},
            (
                GraphNodeBinding("n1", "tessera.input", "1.0", "deterministic",
                                 "strict", (), "required"),
                GraphNodeBinding("n2", "solver.linear-static", "2.1", "deterministic",
                                 "strict", ("solver.linear",), "required"),
            ),
            "1",
        )


def test_node_policy_must_match_canonical_node_type_manifest() -> None:
    nodes = list(make_binding().nodes)
    nodes[1] = GraphNodeBinding(
        "n2", "solver.linear-static", "2.1", "nondeterministic", "strict",
        ("solver.linear",), "required",
    )
    with pytest.raises(ValueError, match="does not match canonical manifest"):
        replace(make_binding(), nodes=tuple(nodes))


def test_admission_request_maps_to_existing_cal_protocol() -> None:
    binding = make_binding()
    request = binding.admission_request(
        request_id="admit-1",
        version_manifest={
            "contract_version": "1", "task_version": "1", "model_version": "1",
            "software_version": "1", "policy_version": "1", "verifier_version": "1",
        },
        artifact_attestation={"attestation_hash": "a" * 64, "artifacts": []},
        verifier={"verifier_id": "graph-verifier", "verifier_sha256": "b" * 64,
                  "verifier_version": "1"},
    )
    assert request["protocol"] == PROTOCOL
    assert request["operation"] == "admit_execution"
    assert request["payload"]["execution"]["model_fingerprint"] == binding.graph_fingerprint
    assert request["payload"]["cal_binding"]["task"]["input_hash"] == binding.task.input_hash
    assert request["payload"]["execution"]["input"] == request["payload"]["cal_binding"]["task"]["inputs"]


def test_verification_request_binds_exact_node_set_and_output() -> None:
    binding = make_binding()
    request = binding.verification_request(
        request_id="verify-1", admission_id="admission-1", cal_binding_hash="c" * 64,
        status="SUCCEEDED", return_code=0,
        node_results={
            "n1": {"status": "SUCCEEDED", "output_hash": "d" * 64},
            "n2": {"status": "SUCCEEDED", "output_hash": "e" * 64},
        },
        outputs={"displacement_mm": 4.2},
    )
    result = request["payload"]["execution_result"]
    assert result["output"]["graph_fingerprint"] == binding.graph_fingerprint
    assert set(result["output"]["node_results"]) == {"n1", "n2"}
    assert request["payload"]["binding_hash"] == "c" * 64


def test_missing_or_extra_node_result_is_rejected() -> None:
    binding = make_binding()
    args = dict(
        request_id="verify-1", admission_id="admission-1", cal_binding_hash="c" * 64,
        status="SUCCEEDED", return_code=0, outputs={},
    )
    with pytest.raises(ValueError, match="exactly"):
        binding.verification_request(**args, node_results={"n1": {"status": "SUCCEEDED"}})
    with pytest.raises(ValueError, match="exactly"):
        binding.verification_request(
            **args,
            node_results={
                "n1": {"status": "SUCCEEDED"}, "n2": {"status": "SUCCEEDED"},
                "n3": {"status": "SUCCEEDED"},
            },
        )


def test_failed_node_cannot_be_reported_as_successful_graph_run() -> None:
    binding = make_binding()
    with pytest.raises(ValueError, match="every admitted node"):
        binding.verification_request(
            request_id="verify-1", admission_id="admission-1", cal_binding_hash="c" * 64,
            status="SUCCEEDED", return_code=0,
            node_results={
                "n1": {"status": "SUCCEEDED"},
                "n2": {"status": "FAILED", "error_code": "SOLVER_FAILED"},
            },
            outputs={},
        )


def test_failed_graph_run_must_contain_a_failed_or_skipped_node() -> None:
    binding = make_binding()
    with pytest.raises(ValueError, match="non-successful"):
        binding.verification_request(
            request_id="verify-1", admission_id="admission-1", cal_binding_hash="c" * 64,
            status="FAILED", return_code=0,
            node_results={
                "n1": {"status": "SUCCEEDED"}, "n2": {"status": "SUCCEEDED"},
            },
            outputs={},
        )


def test_non_finite_graph_outputs_are_rejected() -> None:
    binding = make_binding()
    with pytest.raises(ValueError, match="finite"):
        binding.verification_request(
            request_id="verify-1", admission_id="admission-1", cal_binding_hash="c" * 64,
            status="SUCCEEDED", return_code=0,
            node_results={
                "n1": {"status": "SUCCEEDED"}, "n2": {"status": "SUCCEEDED"},
            },
            outputs={"displacement_mm": float("nan")},
        )


def test_graph_binding_exposed_snapshots_are_recursively_immutable() -> None:
    binding = make_binding()
    with pytest.raises(TypeError):
        binding.graph_snapshot['graph_id'] = 'tampered'
    with pytest.raises(TypeError):
        binding.graph_snapshot['nodes'][0]['node_id'] = 'tampered'
    with pytest.raises(TypeError):
        binding.external_inputs['scale'] = 9.0
    with pytest.raises(TypeError):
        binding.runtime_snapshot['python'] = '3.99'


def test_graph_verification_rejects_invalid_return_code_and_node_result_shape() -> None:
    binding = make_binding()
    base = dict(request_id='verify-1', admission_id='admission-1', cal_binding_hash='c' * 64,
                status='SUCCEEDED', outputs={},
                node_results={'n1': {'status': 'SUCCEEDED'}, 'n2': {'status': 'SUCCEEDED'}})
    with pytest.raises(ValueError, match='return_code'):
        binding.verification_request(**base, return_code=True)
    with pytest.raises(ValueError, match='must be a mapping'):
        binding.verification_request(**{**base, 'node_results': {'n1': 'SUCCEEDED', 'n2': {'status': 'SUCCEEDED'}}}, return_code=0)
