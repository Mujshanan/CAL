from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from cal_ml_opt_002.validation import validate_instance

SCHEMAS = Path(__file__).resolve().parents[3] / "schemas"


def load_schema(name: str):
    return json.loads((SCHEMAS / name).read_text(encoding="utf-8"))


def test_all_schemas_are_valid_json_schema():
    for name in (
        "certificate.schema.json",
        "revision_closure.schema.json",
        "benchmark_run_manifest.schema.json",
        "one_d_certificate.schema.json",
    ):
        Draft202012Validator.check_schema(load_schema(name))


def test_revision_closure_schema_accepts_well_formed_instance():
    value = {
        "schema_version": "0.1.0",
        "revision_id": "rev-001",
        "canonicalization_profile": "CAL-CJSON-1",
        "components": [
            {"component_id": "g", "component_type": "geometry", "schema_version": "1", "canonical_digest": "a" * 64},
            {"component_id": "m", "component_type": "mesh", "schema_version": "1", "canonical_digest": "b" * 64},
            {"component_id": "p", "component_type": "physics", "schema_version": "1", "canonical_digest": "c" * 64},
            {"component_id": "s", "component_type": "solver", "schema_version": "1", "canonical_digest": "d" * 64},
        ],
        "dependencies": [{"from_component_id": "m", "to_component_id": "g", "dependency_kind": "derived_from"}],
        "closure_digest": {"algorithm": "SHA-256", "value": "e" * 64},
    }
    errors = list(Draft202012Validator(load_schema("revision_closure.schema.json")).iter_errors(value))
    assert errors == []


def test_certificate_schema_rejects_unknown_checker_result():
    value = {
        "schema_version": "0.1.0",
        "certificate_id": "c-1",
        "revision_id": "r-1",
        "closure": {
            "digest_algorithm": "SHA-256", "digest": "a" * 64,
            "manifest_digest": "b" * 64, "canonicalization_profile": "CAL-CJSON-1",
        },
        "evidence": [{
            "evidence_id": "e-1", "evidence_type": "test", "schema_version": "1",
            "payload_digest": "c" * 64, "producer": "test-producer", "source_revision": "r-1"
        }],
        "bounds": [{
            "quantity": "energy_error", "lower": 0, "upper": 1,
            "units": "J", "norm_or_metric": "energy_norm", "estimator": "fixture"
        }],
        "assumptions": [],
        "slack": [{
            "slack_id": "sl-1", "kind": "numerical", "allocated": 1,
            "consumed": 0, "units": "J", "composition_policy": "fixture"
        }],
        "checker": {
            "identity": "checker", "version": "1", "configuration_digest": "d" * 64,
            "result": "MAYBE"
        },
        "lifecycle": {"disposition": "RE_CERTIFIED", "event_id": "evt-1"}
    }
    validator = Draft202012Validator(load_schema("certificate.schema.json"))
    assert list(validator.iter_errors(value))


def test_run_manifest_schema_rejects_unknown_test_identifier():
    schema = load_schema("benchmark_run_manifest.schema.json")
    validator = Draft202012Validator(schema)
    instance = {
        "specification_version": "0.1.0",
        "source_commit": "1234567",
        "test_id": "T99",
        "fixture_version": "fixture-1",
        "runtime": {"platform": "linux", "python_or_runtime_version": "3.12"},
        "inputs": [],
        "realized_state": {
            "geometry_digest": "a" * 64, "mesh_digest": "b" * 64,
            "physics_digest": "c" * 64, "solver_config_digest": "d" * 64
        },
        "solver": {"identity": "solver", "version": "1"},
        "checker": {"identity": "checker", "version": "1"},
        "ground_truth": "VALID",
        "cal_decision": "PASS",
        "artifacts": []
    }
    assert list(validator.iter_errors(instance))



def test_validation_api_returns_path_qualified_errors():
    schema = {"type": "object", "required": ["revision"], "properties": {"revision": {"type": "string"}}}
    errors = validate_instance({"revision": 7}, schema)
    assert errors
    assert errors[0].startswith("$.revision:")
