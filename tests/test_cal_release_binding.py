import pytest

from cal.anchoring import Ed25519Signer
from cal.contracts import Verdict
from cal.release_binding import (
    BindingSnapshot,
    FreezeEnvelope,
    REQUIRED_COMPONENTS,
    recheck_before_release,
)


def snapshot(**overrides):
    values = {
        "canonical_definitions": {"equations": "def-v1", "tolerance": 1e-6},
        "interface_registry": {"schema": "if-v1", "outputs": ["result", "residual"]},
        "code_identity": {"git_tree": "a" * 40, "build_digest": "b" * 64},
        "dependency_closure": {"complete": True, "items": ["numpy==2.0.0"]},
        "numerical_environment": {"python": "3.12", "platform": "linux-x86_64"},
        "input_evidence_digests": {"input": "c" * 64, "evidence": "d" * 64},
        "verifier_policy": {"verifier": "v2", "policy": "p3"},
        "format_versions": {"schema": 1, "canonicalization": "cal-python-json-v1"},
    }
    assert set(values) == REQUIRED_COMPONENTS
    values.update(overrides)
    return BindingSnapshot(values)


def setup():
    signer = Ed25519Signer.generate()
    frozen = snapshot()
    envelope = FreezeEnvelope.create(
        project_id="project-1", revision_id="revision-7",
        freeze_sequence=12, snapshot=frozen, signer=signer,
    )
    return signer, frozen, envelope


def recheck(envelope, release, signer, **overrides):
    args = {
        "envelope": envelope,
        "release_snapshot": release,
        "trusted_public_keys": {signer.key_id: signer.public_key_bytes},
        "expected_project_id": "project-1",
        "expected_revision_id": "revision-7",
        "authoritative_freeze_sequence": 12,
        "anchor_valid": True,
    }
    args.update(overrides)
    return recheck_before_release(**args)


def test_unchanged_binding_passes():
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(), signer)
    assert result.verdict is Verdict.PASS
    assert result.reason_code == "freeze_release_binding_match"
    assert result.freeze_binding_key == result.release_binding_key


@pytest.mark.parametrize("component,changed", [
    ("canonical_definitions", {"equations": "def-v2", "tolerance": 1e-6}),
    ("code_identity", {"git_tree": "e" * 40, "build_digest": "b" * 64}),
    ("dependency_closure", {"complete": True, "items": ["numpy==2.1.0"]}),
    ("numerical_environment", {"python": "3.13", "platform": "linux-x86_64"}),
    ("interface_registry", {"schema": "if-v2", "outputs": ["result"]}),
    ("input_evidence_digests", {"input": "f" * 64, "evidence": "d" * 64}),
    ("verifier_policy", {"verifier": "v3", "policy": "p3"}),
    ("format_versions", {"schema": 2, "canonicalization": "cal-python-json-v1"}),
])
def test_any_bound_component_change_fails(component, changed):
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(**{component: changed}), signer)
    assert result.verdict is Verdict.FAIL
    assert result.reason_code == "freeze_release_key_mismatch"


def test_missing_release_snapshot_abstains():
    signer, _, envelope = setup()
    result = recheck(envelope, None, signer)
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_code == "release_evidence_incomplete"


def test_missing_authoritative_anchor_state_abstains():
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(), signer, anchor_valid=None)
    assert result.verdict is Verdict.ABSTAIN


def test_invalid_anchor_fails():
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(), signer, anchor_valid=False)
    assert result.verdict is Verdict.FAIL
    assert result.reason_code == "freeze_anchor_invalid"


def test_missing_trusted_signing_key_abstains():
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(), signer, trusted_public_keys={})
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_code == "freeze_signing_key_unavailable"


def test_tampered_signature_fails():
    signer, _, envelope = setup()
    tampered = FreezeEnvelope(
        project_id=envelope.project_id,
        revision_id=envelope.revision_id,
        freeze_sequence=envelope.freeze_sequence,
        binding_key=envelope.binding_key,
        key_id=envelope.key_id,
        signature="AAAA",
    )
    result = recheck(tampered, snapshot(), signer)
    assert result.verdict is Verdict.FAIL
    assert result.reason_code == "freeze_signature_invalid"


def test_scope_mismatch_fails():
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(), signer, expected_revision_id="revision-8")
    assert result.verdict is Verdict.FAIL
    assert result.reason_code == "freeze_scope_mismatch"


def test_stale_or_forked_freeze_sequence_fails():
    signer, _, envelope = setup()
    result = recheck(envelope, snapshot(), signer, authoritative_freeze_sequence=13)
    assert result.verdict is Verdict.FAIL
    assert result.reason_code == "freeze_sequence_stale_or_forked"


def test_incomplete_component_set_is_rejected_at_snapshot_construction():
    with pytest.raises(ValueError, match="binding components incomplete"):
        BindingSnapshot({"canonical_definitions": {"equations": "only-one"}})


def test_non_json_binding_value_is_rejected():
    values = snapshot().components.copy()
    values["code_identity"] = {"unserializable": object()}
    with pytest.raises(TypeError):
        BindingSnapshot(values)


def test_incomplete_dependency_closure_cannot_be_frozen():
    signer = Ed25519Signer.generate()
    incomplete = snapshot(dependency_closure={"complete": False, "items": []})
    with pytest.raises(ValueError, match="incomplete dependency closure"):
        FreezeEnvelope.create(
            project_id="project-1", revision_id="revision-7",
            freeze_sequence=12, snapshot=incomplete, signer=signer,
        )


def test_release_with_incomplete_dependency_closure_abstains():
    signer, _, envelope = setup()
    incomplete = snapshot(dependency_closure={"complete": False, "items": []})
    result = recheck(envelope, incomplete, signer)
    assert result.verdict is Verdict.ABSTAIN
    assert result.reason_code == "dependency_closure_incomplete"
