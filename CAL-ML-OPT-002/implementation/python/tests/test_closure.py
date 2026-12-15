from cal_ml_opt_002.closure import compute_closure_digest, validate_closure, verify_closure_digest


def make_closure():
    value = {
        "schema_version": "0.1.0",
        "revision_id": "rev-1",
        "canonicalization_profile": "CAL-CJSON-1",
        "components": [
            {"component_id": "geometry", "component_type": "geometry", "schema_version": "1", "canonical_digest": "a" * 64},
            {"component_id": "mesh", "component_type": "mesh", "schema_version": "1", "canonical_digest": "b" * 64},
            {"component_id": "physics", "component_type": "physics", "schema_version": "1", "canonical_digest": "c" * 64},
            {"component_id": "solver", "component_type": "solver", "schema_version": "1", "canonical_digest": "d" * 64},
        ],
        "dependencies": [
            {"from_component_id": "mesh", "to_component_id": "geometry", "dependency_kind": "derived_from"}
        ],
        "closure_digest": {"algorithm": "SHA-256", "value": "0" * 64},
    }
    value["closure_digest"]["value"] = compute_closure_digest(value)
    return value


def test_closure_digest_round_trip_and_validation():
    closure = make_closure()
    assert verify_closure_digest(closure)
    result = validate_closure(closure)
    assert result.valid
    assert result.component_ids == {"geometry", "mesh", "physics", "solver"}


def test_tampered_component_invalidates_digest():
    closure = make_closure()
    closure["components"][0]["canonical_digest"] = "f" * 64
    assert not verify_closure_digest(closure)
    assert not validate_closure(closure).valid


def test_missing_required_component_type_is_incomplete():
    closure = make_closure()
    closure["components"] = [c for c in closure["components"] if c["component_type"] != "physics"]
    closure["closure_digest"]["value"] = compute_closure_digest(closure)
    result = validate_closure(closure)
    assert not result.complete
    assert not result.valid


def test_dependency_reference_to_absent_component_is_rejected():
    closure = make_closure()
    closure["dependencies"].append({
        "from_component_id": "mesh", "to_component_id": "absent", "dependency_kind": "derived_from"
    })
    closure["closure_digest"]["value"] = compute_closure_digest(closure)
    assert not validate_closure(closure).valid


def test_dependency_cycle_is_rejected():
    closure = make_closure()
    closure["dependencies"].append({
        "from_component_id": "geometry", "to_component_id": "mesh", "dependency_kind": "derived_from"
    })
    closure["closure_digest"]["value"] = compute_closure_digest(closure)
    result = validate_closure(closure)
    assert any("cycle" in error for error in result.errors)



def test_unsupported_canonicalization_profile_is_rejected():
    closure = make_closure()
    closure["canonicalization_profile"] = "UNRESTRICTED-JSON"
    closure["closure_digest"]["value"] = compute_closure_digest(closure)
    result = validate_closure(closure)
    assert not result.valid
    assert any("canonicalization profile" in error for error in result.errors)
